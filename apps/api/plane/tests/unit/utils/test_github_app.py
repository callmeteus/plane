# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub App helpers: manifest, manifest-code conversion, app JWT, installation tokens."""

from unittest.mock import MagicMock, patch

import jwt
import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from plane.utils.github_app import (
    GitHubAppError,
    build_app_jwt,
    build_manifest,
    convert_manifest_code,
    default_app_name,
    get_installation_access_token,
    is_valid_github_login,
    manifest_form_url,
)


@pytest.fixture(scope="module")
def rsa_keys():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    public_pem = (
        key.public_key()
        .public_bytes(encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private_pem, public_pem


def _response(status_code, data):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = data
    return response


@pytest.mark.unit
class TestAppJwt:
    def test_signed_rs256_with_backdated_iat_and_short_exp(self, rsa_keys):
        private_pem, public_pem = rsa_keys

        token = build_app_jwt(12345, private_pem, now=1_700_000_000)

        assert jwt.get_unverified_header(token)["alg"] == "RS256"
        claims = jwt.decode(token, public_pem, algorithms=["RS256"], options={"verify_exp": False})
        assert claims == {"iat": 1_700_000_000 - 60, "exp": 1_700_000_000 + 540, "iss": "12345"}
        # GitHub refuses JWTs that live longer than 10 minutes
        assert claims["exp"] - claims["iat"] <= 600

    def test_a_fresh_jwt_verifies_now(self, rsa_keys):
        private_pem, public_pem = rsa_keys

        claims = jwt.decode(build_app_jwt("7", private_pem), public_pem, algorithms=["RS256"])

        assert claims["iss"] == "7"

    @pytest.mark.parametrize("app_id,key", [("", "pem"), ("1", ""), (None, None)])
    def test_requires_app_id_and_key(self, app_id, key):
        with pytest.raises(GitHubAppError):
            build_app_jwt(app_id, key)


@pytest.mark.unit
class TestInstallationAccessToken:
    def test_posts_the_app_jwt_and_returns_the_token(self, rsa_keys):
        private_pem, public_pem = rsa_keys
        with (
            patch("plane.utils.github_app.get_app_credentials", return_value=("99", private_pem)),
            patch(
                "plane.utils.github_app.requests.post",
                return_value=_response(201, {"token": "ghs_abc", "expires_at": "2026-12-09T12:00:00Z"}),
            ) as mock_post,
        ):
            result = get_installation_access_token(4242)

        assert result == {"token": "ghs_abc", "expires_at": "2026-12-09T12:00:00Z"}
        assert mock_post.call_args.args[0] == "https://api.github.com/app/installations/4242/access_tokens"
        bearer = mock_post.call_args.kwargs["headers"]["Authorization"].removeprefix("Bearer ")
        assert jwt.decode(bearer, public_pem, algorithms=["RS256"])["iss"] == "99"

    def test_refusal_raises(self, rsa_keys):
        with (
            patch("plane.utils.github_app.get_app_credentials", return_value=("99", rsa_keys[0])),
            patch("plane.utils.github_app.requests.post", return_value=_response(404, {"message": "Not Found"})),
        ):
            with pytest.raises(GitHubAppError):
                get_installation_access_token(4242)

    def test_rejects_a_non_numeric_installation_id(self):
        with pytest.raises(GitHubAppError):
            get_installation_access_token("../app")


@pytest.mark.unit
class TestManifest:
    def test_urls_permissions_and_events(self):
        manifest = build_manifest(
            name="Plane plane.example.com",
            web_url="https://plane.example.com/",
            admin_url="https://plane.example.com/god-mode/external-applications/github",
        )

        assert manifest == {
            "name": "Plane plane.example.com",
            "url": "https://plane.example.com",
            "hook_attributes": {"url": "https://plane.example.com/api/github/webhook/", "active": True},
            "redirect_url": "https://plane.example.com/god-mode/external-applications/github",
            "callback_urls": [
                "https://plane.example.com/auth/github/callback/",
                "https://plane.example.com/auth/spaces/github/callback/",
            ],
            "setup_url": "https://plane.example.com/api/github/installations/callback/",
            "setup_on_update": True,
            "public": False,
            "request_oauth_on_install": False,
            "default_permissions": {
                "contents": "read",
                "pull_requests": "write",
                "metadata": "read",
                "members": "read",
                "email_addresses": "read",
            },
            "default_events": ["push", "pull_request", "create", "delete"],
        }

    def test_public_flag(self):
        assert build_manifest("n", "https://x.dev", "https://x.dev/god-mode/", public=True)["public"] is True

    def test_form_url_for_user_and_organization(self):
        assert manifest_form_url("s1") == "https://github.com/settings/apps/new?state=s1"
        assert manifest_form_url("s1", "acme") == "https://github.com/organizations/acme/settings/apps/new?state=s1"

    def test_default_name_uses_host_and_github_limit(self):
        assert default_app_name("https://planner.e7.dev") == "Plane planner.e7.dev"
        assert len(default_app_name("https://" + "a" * 60 + ".example.com")) <= 34
        assert default_app_name("") == "Plane"

    @pytest.mark.parametrize("login", ["acme", "Acme-Corp", "a1", "a" * 39])
    def test_valid_logins(self, login):
        assert is_valid_github_login(login)

    @pytest.mark.parametrize("login", ["", "-acme", "acme-", "ac--me", "acme/../x", "a b", "a" * 40, None])
    def test_invalid_logins(self, login):
        assert not is_valid_github_login(login)


@pytest.mark.unit
class TestConvertManifestCode:
    APP = {
        "id": 1,
        "slug": "plane-x",
        "client_id": "Iv23abc",
        "client_secret": "secret",
        "pem": "-----BEGIN RSA PRIVATE KEY-----",
        "webhook_secret": "hook",
        "owner": {"login": "acme"},
    }

    def test_posts_to_the_conversion_endpoint(self):
        with patch("plane.utils.github_app.requests.post", return_value=_response(201, self.APP)) as mock_post:
            assert convert_manifest_code("abc123") == self.APP

        assert mock_post.call_args.args[0] == "https://api.github.com/app-manifests/abc123/conversions"
        assert mock_post.call_args.kwargs["headers"]["Accept"] == "application/vnd.github+json"

    def test_rejected_code_raises(self):
        with patch("plane.utils.github_app.requests.post", return_value=_response(404, {"message": "Not Found"})):
            with pytest.raises(GitHubAppError):
                convert_manifest_code("abc123")

    def test_network_error_raises(self):
        with patch("plane.utils.github_app.requests.post", side_effect=requests.ConnectionError):
            with pytest.raises(GitHubAppError):
                convert_manifest_code("abc123")

    def test_incomplete_response_raises(self):
        with patch("plane.utils.github_app.requests.post", return_value=_response(201, {"id": 1})):
            with pytest.raises(GitHubAppError):
                convert_manifest_code("abc123")

    def test_code_cannot_change_the_path(self):
        with patch("plane.utils.github_app.requests.post") as mock_post:
            with pytest.raises(GitHubAppError):
                convert_manifest_code("../../user")
        mock_post.assert_not_called()
