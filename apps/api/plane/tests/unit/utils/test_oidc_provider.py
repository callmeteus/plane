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


USERINFO = {"sub": "1", "email": "dev@example.com", "email_verified": True, "given_name": "Dev"}
GROUPS_ON = {"OIDC_GROUPS_CLAIM": "groups"}


def _scope(provider):
    return parse_qs(urlparse(provider.get_auth_url()).query)["scope"][0]


@pytest.mark.unit
class TestOIDCGroups:
    def _provider_with_user(self, userinfo, config=None):
        provider, _ = _provider(config=config, code="code")
        provider.token_data = {"access_token": "token"}
        with patch.object(OIDCOAuthProvider, "get_user_response", return_value=userinfo):
            provider.set_user_data()
        return provider

    def test_groups_scope_is_requested_when_a_claim_is_configured(self):
        provider, _ = _provider(config=GROUPS_ON)
        assert _scope(provider) == "openid email profile groups"
        assert provider.scope == "openid email profile groups"

    @pytest.mark.parametrize("claim", [None, "", "   "])
    def test_scope_is_unchanged_without_a_claim(self, claim):
        provider, _ = _provider(config={"OIDC_GROUPS_CLAIM": claim})
        assert _scope(provider) == "openid email profile"
        # the class default stays untouched for the next instances
        assert OIDCOAuthProvider.scope == "openid email profile"

    def test_keeps_the_groups_of_the_configured_claim(self):
        provider = self._provider_with_user(
            {**USERINFO, "roles": ["Even7 - Dev", 7, None, "Even7 - SRE"], "groups": ["ignored"]},
            config={"OIDC_GROUPS_CLAIM": "roles"},
        )
        assert provider.groups == ["Even7 - Dev", "Even7 - SRE"]

    @pytest.mark.parametrize("claim_value", ["Even7 - Dev", {"name": "Even7 - Dev"}, None])
    def test_malformed_or_missing_claim_leaves_groups_unknown(self, claim_value):
        userinfo = {**USERINFO}
        if claim_value is not None:
            userinfo["groups"] = claim_value
        provider = self._provider_with_user(userinfo, config=GROUPS_ON)
        assert provider.groups is None

    def test_groups_are_not_read_without_a_claim(self):
        provider = self._provider_with_user({**USERINFO, "groups": ["Even7 - Dev"]}, config={"OIDC_GROUPS_CLAIM": ""})
        assert provider.groups is None

    def _authenticate(self, provider, sync):
        user = MagicMock()
        with (
            patch("plane.authentication.adapter.oauth.OauthAdapter.authenticate", return_value=user),
            patch("plane.authentication.provider.oauth.oidc.sync_identity_group_memberships", sync),
        ):
            return user, provider.authenticate()

    def test_authenticate_syncs_the_workspace_groups(self):
        provider = self._provider_with_user({**USERINFO, "groups": ["Even7 - Dev"]}, config=GROUPS_ON)
        sync = MagicMock()
        user, result = self._authenticate(provider, sync)
        assert result is user
        sync.assert_called_once_with(user, ["Even7 - Dev"])

    def test_an_empty_group_list_is_synced(self):
        provider = self._provider_with_user({**USERINFO, "groups": []}, config=GROUPS_ON)
        sync = MagicMock()
        user, _ = self._authenticate(provider, sync)
        sync.assert_called_once_with(user, [])

    @pytest.mark.parametrize(
        "config,userinfo",
        [
            ({"OIDC_GROUPS_CLAIM": ""}, {**USERINFO, "groups": ["Even7 - Dev"]}),
            (GROUPS_ON, USERINFO),
            (GROUPS_ON, {**USERINFO, "groups": "Even7 - Dev"}),
        ],
    )
    def test_no_sync_when_off_or_when_the_claim_is_unusable(self, config, userinfo):
        provider = self._provider_with_user(userinfo, config=config)
        sync = MagicMock()
        self._authenticate(provider, sync)
        sync.assert_not_called()

    def test_a_sync_error_does_not_fail_the_login(self):
        provider = self._provider_with_user({**USERINFO, "groups": ["Even7 - Dev"]}, config=GROUPS_ON)
        sync = MagicMock(side_effect=RuntimeError("boom"))
        with patch("plane.authentication.provider.oauth.oidc.log_exception") as log:
            user, result = self._authenticate(provider, sync)
        assert result is user
        log.assert_called_once()
