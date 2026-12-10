# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the God Mode GitHub App endpoints (manifest flow).

POST /api/instances/github-app/manifest/ returns the manifest and a one-time state;
POST /api/instances/github-app/ exchanges GitHub's code for the app credentials;
DELETE /api/instances/github-app/ disconnects it. Only instance admins may call them,
and the private key / webhook secret never leave the server.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration
from plane.license.utils.encryption import decrypt_data, encrypt_data

MANIFEST_URL = "/api/instances/github-app/manifest/"
APP_URL = "/api/instances/github-app/"

CONVERSION = {
    "id": 424242,
    "slug": "plane-plane-example-com",
    "name": "Plane plane.example.com",
    "html_url": "https://github.com/apps/plane-plane-example-com",
    "owner": {"login": "acme", "id": 1, "type": "Organization"},
    "client_id": "Iv23appclient",
    "client_secret": "app-client-secret",
    "webhook_secret": "app-webhook-secret",
    "pem": "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\n",
}


@pytest.fixture(autouse=True)
def urls(settings):
    settings.WEB_URL = "https://plane.example.com"
    settings.ADMIN_BASE_URL = None
    settings.ADMIN_BASE_PATH = "/god-mode/"


@pytest.fixture
def instance(db):
    instance, _ = Instance.objects.update_or_create(
        id=uuid.uuid4(),
        defaults={
            "instance_name": "Test Instance",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    return instance


@pytest.fixture
def admin_client(instance, create_user):
    InstanceAdmin.objects.create(user=create_user, instance=instance, role=20)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return client


@pytest.fixture
def other_admin_client(instance):
    user = User.objects.create(
        email="other-admin@plane.so", username="other-admin", first_name="Other", last_name="Admin"
    )
    InstanceAdmin.objects.create(user=user, instance=instance, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _value(key):
    row = InstanceConfiguration.objects.filter(key=key).first()
    if row is None:
        return None
    return decrypt_data(row.value) if row.is_encrypted else row.value


def _set(key, value, is_encrypted=False):
    InstanceConfiguration.objects.update_or_create(
        key=key,
        defaults={
            "value": encrypt_data(value) if is_encrypted else value,
            "category": "GITHUB",
            "is_encrypted": is_encrypted,
        },
    )


def _conversion_response(status_code=201, data=None):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = CONVERSION if data is None else data
    return response


def _start(client, **body):
    response = client.post(MANIFEST_URL, {"target": "user", **body}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data


def _finish(client, state, code="manifest-code", conversion=None):
    with patch(
        "plane.utils.github_app.requests.post", return_value=conversion or _conversion_response()
    ) as mock_post:
        response = client.post(APP_URL, {"code": code, "state": state}, format="json")
    return response, mock_post


@pytest.mark.contract
class TestGitHubAppManifest:
    @pytest.mark.django_db
    def test_manifest_urls_permissions_events_and_state(self, admin_client, create_user):
        data = _start(admin_client)

        manifest = data["manifest"]
        assert manifest["name"] == "Plane plane.example.com"
        assert manifest["url"] == "https://plane.example.com"
        assert manifest["hook_attributes"] == {"url": "https://plane.example.com/api/github/webhook/", "active": True}
        assert manifest["redirect_url"] == "https://plane.example.com/god-mode/external-applications/github"
        assert manifest["callback_urls"] == [
            "https://plane.example.com/auth/github/callback/",
            "https://plane.example.com/auth/spaces/github/callback/",
        ]
        assert manifest["setup_url"] == "https://plane.example.com/api/github/installations/callback/"
        assert manifest["setup_on_update"] is True
        assert manifest["public"] is False
        assert manifest["request_oauth_on_install"] is False
        assert manifest["default_permissions"] == {
            "contents": "read",
            "pull_requests": "write",
            "metadata": "read",
            "members": "read",
            "emails": "read",
        }
        assert manifest["default_events"] == ["push", "pull_request", "create", "delete"]
        assert data["url"] == f"https://github.com/settings/apps/new?state={data['state']}"
        # The state is stored server-side, bound to the admin who started the flow
        stored = cache.get(f"github_app_manifest_state:{data['state']}")
        assert stored["user_id"] == str(create_user.id)

    @pytest.mark.django_db
    def test_organization_target_custom_name_and_public(self, admin_client):
        data = _start(admin_client, target="organization", organization="acme", name="Acme Plane", public=True)

        assert data["url"] == f"https://github.com/organizations/acme/settings/apps/new?state={data['state']}"
        assert data["manifest"]["name"] == "Acme Plane"
        assert data["manifest"]["public"] is True

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "body",
        [
            {"target": "organization", "organization": "acme/../evil"},
            {"target": "organization", "organization": ""},
            {"target": "enterprise"},
            {"target": "user", "name": "x" * 35},
        ],
    )
    def test_invalid_requests(self, admin_client, body):
        response = admin_client.post(MANIFEST_URL, body, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_refused_while_an_app_is_connected(self, admin_client):
        _set("GITHUB_APP_ID", "1")

        response = admin_client.post(MANIFEST_URL, {"target": "user"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestGitHubAppConversion:
    @pytest.mark.django_db
    def test_stores_credentials_and_returns_only_public_fields(self, admin_client):
        _set("IS_GITHUB_ENABLED", "0")
        state = _start(admin_client)["state"]

        response, mock_post = _finish(admin_client, state)

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert mock_post.call_args.args[0] == "https://api.github.com/app-manifests/manifest-code/conversions"
        assert response.data == {
            "is_configured": True,
            "app_id": "424242",
            "slug": "plane-plane-example-com",
            "html_url": "https://github.com/apps/plane-plane-example-com",
            "owner": "acme",
            "owner_type": "Organization",
            "permissions_url": "https://github.com/organizations/acme/settings/apps/plane-plane-example-com/permissions",
            "client_id": "Iv23appclient",
            "login_uses_app": True,
        }
        body = str(response.data)
        for secret in ("app-client-secret", "app-webhook-secret", "PRIVATE KEY"):
            assert secret not in body

        # Secrets are stored encrypted
        for key, plain in [
            ("GITHUB_APP_PRIVATE_KEY", CONVERSION["pem"]),
            ("GITHUB_APP_WEBHOOK_SECRET", "app-webhook-secret"),
            ("GITHUB_CLIENT_SECRET", "app-client-secret"),
        ]:
            row = InstanceConfiguration.objects.get(key=key)
            assert row.is_encrypted is True
            assert row.value != plain
            assert decrypt_data(row.value) == plain
        # The login reuses the app's OAuth credentials but stays off until the admin turns it on
        assert _value("GITHUB_CLIENT_ID") == "Iv23appclient"
        assert _value("GITHUB_APP_ID") == "424242"
        assert _value("GITHUB_APP_OWNER") == "acme"
        assert _value("IS_GITHUB_ENABLED") == "0"

    @pytest.mark.django_db
    def test_secret_keys_are_hidden_from_the_configuration_endpoint(self, admin_client):
        state = _start(admin_client)["state"]
        _finish(admin_client, state)
        cache.clear()

        response = admin_client.get("/api/instances/configurations/")

        keys = {item["key"] for item in response.data}
        assert "GITHUB_APP_ID" in keys
        assert "GITHUB_APP_PRIVATE_KEY" not in keys
        assert "GITHUB_APP_WEBHOOK_SECRET" not in keys
        assert "app-webhook-secret" not in str(response.data)

        # ...and cannot be overwritten through it
        admin_client.patch("/api/instances/configurations/", {"GITHUB_APP_PRIVATE_KEY": "x"}, format="json")
        assert _value("GITHUB_APP_PRIVATE_KEY") == CONVERSION["pem"]

    @pytest.mark.django_db
    def test_instance_exposes_the_app_slug(self, admin_client, api_client):
        state = _start(admin_client)["state"]
        _finish(admin_client, state)
        cache.clear()

        response = api_client.get("/api/instances/")

        assert response.data["config"]["github_app_name"] == "plane-plane-example-com"

    @pytest.mark.django_db
    def test_unknown_state_is_rejected(self, admin_client):
        response, mock_post = _finish(admin_client, "not-a-state")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()
        assert _value("GITHUB_APP_ID") in (None, "")

    @pytest.mark.django_db
    def test_expired_state_is_rejected(self, admin_client):
        state = _start(admin_client)["state"]
        cache.delete(f"github_app_manifest_state:{state}")

        response, mock_post = _finish(admin_client, state)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()

    @pytest.mark.django_db
    def test_state_of_another_admin_is_rejected(self, admin_client, other_admin_client):
        state = _start(admin_client)["state"]

        response, mock_post = _finish(other_admin_client, state)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()

    @pytest.mark.django_db
    def test_state_is_single_use(self, admin_client):
        state = _start(admin_client)["state"]
        _finish(admin_client, state)

        response, mock_post = _finish(admin_client, state)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()

    @pytest.mark.django_db
    def test_github_refusal_stores_nothing(self, admin_client):
        state = _start(admin_client)["state"]

        response, _ = _finish(
            admin_client, state, conversion=_conversion_response(422, {"message": "Validation Failed"})
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert _value("GITHUB_APP_ID") in (None, "")


@pytest.mark.contract
class TestGitHubAppPermissions:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "method,url,body",
        [
            ("post", MANIFEST_URL, {"target": "user"}),
            ("post", APP_URL, {"code": "c", "state": "s"}),
            ("get", APP_URL, None),
            ("delete", APP_URL, None),
        ],
    )
    def test_non_admin_gets_403(self, session_client, instance, method, url, body):
        with patch("plane.utils.github_app.requests.post") as mock_post:
            response = getattr(session_client, method)(url, body, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        mock_post.assert_not_called()

    @pytest.mark.django_db
    def test_anonymous_is_refused(self, api_client, instance):
        response = api_client.post(MANIFEST_URL, {"target": "user"}, format="json")

        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


@pytest.mark.contract
class TestGitHubAppDisconnect:
    @pytest.mark.django_db
    def test_clears_the_app_and_turns_off_a_login_using_it(self, admin_client):
        state = _start(admin_client)["state"]
        _finish(admin_client, state)
        _set("IS_GITHUB_ENABLED", "1")

        response = admin_client.delete(APP_URL)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        for key in (
            "GITHUB_APP_ID",
            "GITHUB_APP_SLUG",
            "GITHUB_APP_HTML_URL",
            "GITHUB_APP_OWNER",
            "GITHUB_APP_CLIENT_ID",
            "GITHUB_APP_PRIVATE_KEY",
            "GITHUB_APP_WEBHOOK_SECRET",
            "GITHUB_CLIENT_ID",
            "GITHUB_CLIENT_SECRET",
        ):
            assert _value(key) == "", key
        assert _value("IS_GITHUB_ENABLED") == "0"
        assert admin_client.get(APP_URL).data["is_configured"] is False

    @pytest.mark.django_db
    def test_keeps_a_login_with_its_own_oauth_app(self, admin_client):
        state = _start(admin_client)["state"]
        _finish(admin_client, state)
        # The admin later typed the credentials of a classic OAuth App by hand
        _set("GITHUB_CLIENT_ID", "classic-client")
        _set("GITHUB_CLIENT_SECRET", "classic-secret", is_encrypted=True)
        _set("IS_GITHUB_ENABLED", "1")

        response = admin_client.delete(APP_URL)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert _value("GITHUB_APP_ID") == ""
        assert _value("GITHUB_CLIENT_ID") == "classic-client"
        assert _value("GITHUB_CLIENT_SECRET") == "classic-secret"
        assert _value("IS_GITHUB_ENABLED") == "1"


@pytest.mark.contract
def test_permissions_url_points_to_the_owner_settings():
    from plane.license.api.views.github_app import _permissions_url

    assert (
        _permissions_url("plane-x", "acme", "Organization")
        == "https://github.com/organizations/acme/settings/apps/plane-x/permissions"
    )
    assert _permissions_url("plane-x", "someone", "User") == "https://github.com/settings/apps/plane-x/permissions"
    assert _permissions_url("", "acme", "Organization") == ""
