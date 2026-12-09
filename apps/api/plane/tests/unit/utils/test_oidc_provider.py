# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from django.test import RequestFactory

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.authentication.provider.oauth.oidc import OIDCOAuthProvider

ISSUER = "https://auth.example.com/application/o/plane/"
DISCOVERY = {
    "issuer": ISSUER,
    "authorization_endpoint": "https://auth.example.com/application/o/authorize/",
    "token_endpoint": "https://auth.example.com/application/o/token/",
    "userinfo_endpoint": "https://auth.example.com/application/o/userinfo/",
}
CONFIG = {
    "OIDC_ISSUER_URL": ISSUER,
    "OIDC_CLIENT_ID": "client-id",
    "OIDC_CLIENT_SECRET": "client-secret",
    "OIDC_ALLOW_SIGNUP": "1",
    "ENABLE_SIGNUP": "0",
}


def _config(overrides=None):
    values = {**CONFIG, **(overrides or {})}

    def get_configuration_value(keys):
        return tuple(values.get(item["key"]) for item in keys)

    return get_configuration_value


def _discovery_response(document):
    response = MagicMock()
    response.json.return_value = document
    response.raise_for_status.return_value = None
    return response


def _provider(config=None, document=None, **kwargs):
    request = RequestFactory().get("/auth/oidc/", HTTP_HOST="plane.example.com")
    with (
        patch("plane.authentication.provider.oauth.oidc.get_configuration_value", side_effect=_config(config)),
        patch(
            "plane.authentication.provider.oauth.oidc.requests.get",
            return_value=_discovery_response(DISCOVERY if document is None else document),
        ) as mock_get,
    ):
        provider = OIDCOAuthProvider(request=request, **kwargs)
    return provider, mock_get


def _error_code(exc_info):
    return exc_info.value.error_code


@pytest.mark.unit
class TestOIDCDiscovery:
    def test_endpoints_come_from_the_discovery_document(self):
        provider, mock_get = _provider(state="abc")

        mock_get.assert_called_once()
        assert (
            mock_get.call_args.args[0]
            == "https://auth.example.com/application/o/plane/.well-known/openid-configuration"
        )
        assert provider.token_url == DISCOVERY["token_endpoint"]
        assert provider.userinfo_url == DISCOVERY["userinfo_endpoint"]

        auth_url = urlparse(provider.get_auth_url())
        assert f"{auth_url.scheme}://{auth_url.netloc}{auth_url.path}" == DISCOVERY["authorization_endpoint"]
        params = parse_qs(auth_url.query)
        assert params["client_id"] == ["client-id"]
        assert params["state"] == ["abc"]
        assert params["scope"] == ["openid email profile"]
        assert params["redirect_uri"] == ["http://plane.example.com/auth/oidc/callback/"]

    @pytest.mark.parametrize("missing", ["OIDC_ISSUER_URL", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"])
    def test_missing_configuration_is_rejected(self, missing):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(config={missing: None})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]

    def test_issuer_must_be_http_url(self):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(config={"OIDC_ISSUER_URL": "file:///etc/passwd"})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]

    def test_document_for_another_issuer_is_rejected(self):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(document={**DISCOVERY, "issuer": "https://evil.example.com/"})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]

    def test_document_with_a_non_http_endpoint_is_rejected(self):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(document={**DISCOVERY, "userinfo_endpoint": "gopher://internal/"})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]

    def test_unreachable_discovery_is_a_provider_error(self):
        request = RequestFactory().get("/auth/oidc/", HTTP_HOST="plane.example.com")
        with (
            patch("plane.authentication.provider.oauth.oidc.get_configuration_value", side_effect=_config()),
            patch(
                "plane.authentication.provider.oauth.oidc.requests.get",
                side_effect=requests.ConnectionError("down"),
            ),
            pytest.raises(AuthenticationException) as exc_info,
        ):
            OIDCOAuthProvider(request=request)
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_OAUTH_PROVIDER_ERROR"]


@pytest.mark.unit
class TestOIDCUserData:
    def _set_user_data(self, userinfo):
        provider, _ = _provider(code="code")
        provider.token_data = {"access_token": "token"}
        with patch.object(OIDCOAuthProvider, "get_user_response", return_value=userinfo):
            provider.set_user_data()
        return provider.user_data

    def test_verified_email_builds_the_user(self):
        data = self._set_user_data(
            {
                "sub": "hashed-id",
                "email": "dev@example.com",
                "email_verified": True,
                "given_name": "Dev",
                "family_name": "Person",
                "picture": "https://auth.example.com/avatar.png",
            }
        )
        assert data["email"] == "dev@example.com"
        assert data["user"]["provider_id"] == "hashed-id"
        assert data["user"]["first_name"] == "Dev"
        assert data["user"]["last_name"] == "Person"
        assert data["user"]["avatar"] == "https://auth.example.com/avatar.png"

    def test_name_falls_back_to_name_then_username(self):
        data = self._set_user_data({"sub": "1", "email": "a@example.com", "email_verified": True, "name": "Full Name"})
        assert data["user"]["first_name"] == "Full Name"
        assert data["user"]["last_name"] == ""
        data = self._set_user_data(
            {"sub": "1", "email": "a@example.com", "email_verified": True, "preferred_username": "akadmin"}
        )
        assert data["user"]["first_name"] == "akadmin"

    @pytest.mark.parametrize("email_verified", [False, None, "false", "1"])
    def test_unverified_email_is_rejected(self, email_verified):
        userinfo = {"sub": "1", "email": "victim@example.com"}
        if email_verified is not None:
            userinfo["email_verified"] = email_verified
        with pytest.raises(AuthenticationException) as exc_info:
            self._set_user_data(userinfo)
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"]

    def test_missing_subject_is_rejected(self):
        with pytest.raises(AuthenticationException) as exc_info:
            self._set_user_data({"email": "a@example.com", "email_verified": True})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["OIDC_OAUTH_PROVIDER_ERROR"]


@pytest.mark.unit
class TestOIDCSignup:
    def _check_signup(self, provider, config):
        with patch("plane.authentication.adapter.base.get_configuration_value", side_effect=_config(config)):
            return provider._Adapter__check_signup("new@example.com")

    def test_creates_accounts_when_public_signup_is_off(self):
        provider, _ = _provider(code="code")
        with patch("plane.authentication.provider.oauth.oidc.get_configuration_value", side_effect=_config()):
            assert self._check_signup(provider, {"ENABLE_SIGNUP": "0"}) is True

    @pytest.mark.django_db
    def test_respects_public_signup_when_allow_signup_is_off(self):
        provider, _ = _provider(code="code")
        with (
            patch(
                "plane.authentication.provider.oauth.oidc.get_configuration_value",
                side_effect=_config({"OIDC_ALLOW_SIGNUP": "0"}),
            ),
            pytest.raises(AuthenticationException) as exc_info,
        ):
            self._check_signup(provider, {"ENABLE_SIGNUP": "0"})
        assert _error_code(exc_info) == AUTHENTICATION_ERROR_CODES["SIGNUP_DISABLED"]
