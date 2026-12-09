# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub login: classic OAuth App tokens and GitHub App user tokens (which expire)."""

from datetime import timedelta
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from django.test import RequestFactory
from django.utils import timezone

from plane.authentication.adapter.error import AUTHENTICATION_ERROR_CODES, AuthenticationException
from plane.authentication.provider.oauth.github import GitHubOAuthProvider

CONFIG = {
    "IS_GITHUB_ENABLED": "1",
    "GITHUB_CLIENT_ID": "Iv23client",
    "GITHUB_CLIENT_SECRET": "client-secret",
    "GITHUB_ORGANIZATION_ID": "",
}


def _config(overrides=None):
    values = {**CONFIG, **(overrides or {})}

    def get_configuration_value(keys):
        return tuple(values.get(item["key"]) for item in keys)

    return get_configuration_value


def _provider(config=None, **kwargs):
    request = RequestFactory().get("/auth/github/", HTTP_HOST="plane.example.com")
    with patch(
        "plane.authentication.provider.oauth.github.get_configuration_value", side_effect=_config(config)
    ):
        return GitHubOAuthProvider(request=request, **kwargs)


def _token_response(data):
    response = MagicMock()
    response.json.return_value = data
    response.raise_for_status.return_value = None
    return response


def _set_token(provider, data):
    with patch("plane.authentication.adapter.oauth.requests.post", return_value=_token_response(data)) as mock_post:
        provider.set_token_data()
    return mock_post


@pytest.mark.unit
class TestGitHubLoginConfiguration:
    def test_auth_url_uses_the_configured_client(self):
        provider = _provider(state="abc")

        params = parse_qs(urlparse(provider.get_auth_url()).query)
        assert params["client_id"] == ["Iv23client"]
        assert params["redirect_uri"] == ["http://plane.example.com/auth/github/callback/"]
        assert params["state"] == ["abc"]

    def test_disabled_login_is_not_configured_even_with_credentials(self):
        # Creating the GitHub App fills in the client id/secret: the switch still decides
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(config={"IS_GITHUB_ENABLED": "0"})

        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["GITHUB_NOT_CONFIGURED"]

    def test_missing_credentials_are_not_configured(self):
        with pytest.raises(AuthenticationException) as exc_info:
            _provider(config={"GITHUB_CLIENT_SECRET": ""})

        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["GITHUB_NOT_CONFIGURED"]


@pytest.mark.unit
class TestGitHubTokenParsing:
    def test_github_app_user_token_expiries_are_relative_seconds(self):
        provider = _provider(code="the-code")
        before = timezone.now()

        mock_post = _set_token(
            provider,
            {
                "access_token": "ghu_token",
                "expires_in": 28800,
                "refresh_token": "ghr_refresh",
                "refresh_token_expires_in": 15897600,
                "scope": "",
                "token_type": "bearer",
            },
        )

        after = timezone.now()
        assert mock_post.call_args.kwargs["data"]["client_secret"] == "client-secret"
        assert provider.token_data["access_token"] == "ghu_token"
        assert provider.token_data["refresh_token"] == "ghr_refresh"
        access_expiry = provider.token_data["access_token_expired_at"]
        refresh_expiry = provider.token_data["refresh_token_expired_at"]
        assert before + timedelta(seconds=28800) <= access_expiry <= after + timedelta(seconds=28800)
        assert before + timedelta(seconds=15897600) <= refresh_expiry <= after + timedelta(seconds=15897600)

    def test_classic_oauth_token_never_expires(self):
        provider = _provider(code="the-code")

        _set_token(provider, {"access_token": "gho_token", "scope": "read:user,user:email", "token_type": "bearer"})

        assert provider.token_data["access_token"] == "gho_token"
        assert provider.token_data["refresh_token"] is None
        assert provider.token_data["access_token_expired_at"] is None
        assert provider.token_data["refresh_token_expired_at"] is None

    def test_malformed_expiry_is_ignored(self):
        provider = _provider(code="the-code")

        _set_token(provider, {"access_token": "ghu_token", "expires_in": "soon", "refresh_token_expires_in": -1})

        assert provider.token_data["access_token_expired_at"] is None
        assert provider.token_data["refresh_token_expired_at"] is None

    def test_error_body_without_token_fails_the_login(self):
        provider = _provider(code="bad-code")

        with pytest.raises(AuthenticationException) as exc_info:
            _set_token(provider, {"error": "bad_verification_code", "error_description": "expired"})

        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["GITHUB_OAUTH_PROVIDER_ERROR"]
