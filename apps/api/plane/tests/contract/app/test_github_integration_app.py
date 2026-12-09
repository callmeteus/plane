# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the workspace GitHub App installation, its setup callback, the webhook receiver
and the work item "Development" endpoint.
"""

import hashlib
import hmac
import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from django.core import signing
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Issue,
    IssueDevelopmentLink,
    Project,
    ProjectMember,
    User,
    Workspace,
    WorkspaceGitHubInstallation,
    WorkspaceGitHubRepository,
    WorkspaceMember,
)
from plane.license.models import InstanceConfiguration
from plane.license.utils.encryption import encrypt_data

ADMIN, MEMBER, GUEST = 20, 15, 5
SECRET = "webhook-s3cret"
STATE_SALT = "plane.github.workspace-installation"
PENDING_SALT = "plane.github.pending-installation"
PICKER_PATH = "/installations/github"
VIEWS = "plane.app.views.workspace.github"

WEBHOOK_URL = "/api/github/webhook/"
CALLBACK_URL = "/api/github/installations/callback/"
PENDING_URL = "/api/github/installations/pending/"


def _set_config(key, value, is_encrypted=False):
    InstanceConfiguration.objects.update_or_create(
        key=key,
        defaults={
            "value": encrypt_data(value) if is_encrypted else value,
            "category": "GITHUB",
            "is_encrypted": is_encrypted,
        },
    )


@pytest.fixture
def github_app(db):
    _set_config("GITHUB_APP_ID", "123")
    _set_config("GITHUB_APP_SLUG", "plane-acme")
    _set_config("GITHUB_APP_PRIVATE_KEY", "-----BEGIN RSA PRIVATE KEY-----", is_encrypted=True)
    _set_config("GITHUB_APP_WEBHOOK_SECRET", SECRET, is_encrypted=True)


def _user(email, workspace, role=MEMBER):
    user = User.objects.create(email=email, username=uuid4().hex)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _installation(workspace, installation_id=555, **extra):
    return WorkspaceGitHubInstallation.objects.create(
        workspace=workspace, installation_id=installation_id, account_login="acme", **extra
    )


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------


def _post_webhook(client, payload, event="push", secret=SECRET, signature=None, delivery=None):
    body = json.dumps(payload).encode()
    headers = {"HTTP_X_GITHUB_EVENT": event, "HTTP_X_GITHUB_DELIVERY": delivery or str(uuid4())}
    if signature is None and secret is not None:
        signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if signature is not None:
        headers["HTTP_X_HUB_SIGNATURE_256"] = signature
    return client.post(WEBHOOK_URL, data=body, content_type="application/json", **headers)


@pytest.mark.contract
@pytest.mark.django_db
class TestWebhook:
    @pytest.fixture(autouse=True)
    def _clear_cache(self):
        cache.clear()

    def test_valid_signature_queues_the_event(self, api_client, github_app, workspace):
        _installation(workspace)
        payload = {"installation": {"id": 555}, "ref": "refs/heads/main"}
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            response = _post_webhook(api_client, payload, delivery="d-1")
        assert response.status_code == status.HTTP_202_ACCEPTED
        delay.assert_called_once_with("push", payload, "d-1")

    @pytest.mark.parametrize(
        "secret,signature",
        [
            (None, None),  # missing header
            ("wrong-secret", None),  # signed with another secret
            (None, "sha256=" + "0" * 64),
            (None, "sha1=abc"),
        ],
    )
    def test_invalid_or_missing_signature_is_401(self, api_client, github_app, workspace, secret, signature):
        _installation(workspace)
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            response = _post_webhook(api_client, {"installation": {"id": 555}}, secret=secret, signature=signature)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        delay.assert_not_called()

    def test_no_app_configured_is_401(self, api_client, workspace):
        _installation(workspace)
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            response = _post_webhook(api_client, {"installation": {"id": 555}})
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        delay.assert_not_called()

    def test_redeliveries_are_deduplicated(self, api_client, github_app, workspace):
        _installation(workspace)
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            first = _post_webhook(api_client, {"installation": {"id": 555}}, delivery="same")
            second = _post_webhook(api_client, {"installation": {"id": 555}}, delivery="same")
        assert (first.status_code, second.status_code) == (202, 202)
        assert second.data["status"] == "duplicate"
        assert delay.call_count == 1

    def test_unknown_installation_is_ignored(self, api_client, github_app, workspace):
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            response = _post_webhook(api_client, {"installation": {"id": 999}})
        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.data["status"] == "ignored"
        delay.assert_not_called()

    def test_ping_and_unhandled_events(self, api_client, github_app, workspace):
        _installation(workspace)
        with patch(f"{VIEWS}.process_github_webhook.delay") as delay:
            assert _post_webhook(api_client, {"zen": "hi"}, event="ping").status_code == 200
            response = _post_webhook(api_client, {"installation": {"id": 555}}, event="star")
        assert response.data["status"] == "ignored"
        delay.assert_not_called()

    def test_invalid_json_is_400(self, api_client, github_app):
        body = b"not json"
        signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        response = api_client.post(
            WEBHOOK_URL,
            data=body,
            content_type="application/json",
            HTTP_X_GITHUB_EVENT="push",
            HTTP_X_HUB_SIGNATURE_256=signature,
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_queued_event_is_processed_end_to_end(self, api_client, github_app, workspace):
        _installation(workspace)
        project = Project.objects.create(name="P", identifier="PROJ", workspace=workspace)
        issue = Issue.objects.create(name="Login", project=project, workspace=workspace)
        payload = {
            "installation": {"id": 555},
            "ref": "PROJ-1-login",
            "ref_type": "branch",
            "repository": {"id": 1, "full_name": "acme/api", "html_url": "https://github.com/acme/api"},
            "sender": {"login": "mona"},
        }
        from plane.bgtasks.github_webhook_task import process_github_webhook

        with patch(f"{VIEWS}.process_github_webhook.delay", side_effect=process_github_webhook):
            response = _post_webhook(api_client, payload, event="create")
        assert response.status_code == status.HTTP_202_ACCEPTED
        assert IssueDevelopmentLink.objects.filter(issue=issue, kind="branch", external_id="PROJ-1-login").exists()


# ---------------------------------------------------------------------------
# Connect URL and installation endpoints
# ---------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.django_db
class TestInstallationEndpoints:
    def test_connect_url_carries_a_signed_state(self, session_client, github_app, workspace, create_user):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/github/installation/connect/")
        assert response.status_code == status.HTTP_200_OK
        url = urlparse(response.data["url"])
        assert (url.netloc, url.path) == ("github.com", "/apps/plane-acme/installations/new")
        state = signing.loads(parse_qs(url.query)["state"][0], salt=STATE_SALT)
        assert state == {"w": str(workspace.id), "u": str(create_user.id)}

    def test_connect_without_app_is_400(self, session_client, workspace):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/github/installation/connect/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_members_read_and_admins_manage(self, github_app, workspace):
        installation = _installation(workspace, account_type="Organization")
        WorkspaceGitHubRepository.objects.create(installation=installation, repository_id=1, full_name="acme/api")
        member = _client(_user("member@example.com", workspace, MEMBER))
        guest = _client(_user("guest@example.com", workspace, GUEST))
        base = f"/api/workspaces/{workspace.slug}/github/installation/"

        response = member.get(base)
        assert response.status_code == status.HTTP_200_OK
        data = response.data["installation"]
        assert data["account_login"] == "acme"
        assert data["manage_url"] == "https://github.com/organizations/acme/settings/installations/555"
        assert [repo["full_name"] for repo in data["repositories"]] == ["acme/api"]
        assert response.data["is_app_configured"] is True

        assert guest.get(base).status_code == status.HTTP_403_FORBIDDEN
        assert member.get(f"{base}connect/").status_code == status.HTTP_403_FORBIDDEN
        assert member.post(f"{base}sync/").status_code == status.HTTP_403_FORBIDDEN
        assert member.delete(base).status_code == status.HTTP_403_FORBIDDEN
        assert WorkspaceGitHubInstallation.objects.filter(pk=installation.pk).exists()

    def test_not_connected(self, session_client, workspace):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/github/installation/")
        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"is_app_configured": False, "installation": None}

    def test_disconnect_keeps_development_links(self, session_client, workspace):
        installation = _installation(workspace)
        repository = WorkspaceGitHubRepository.objects.create(
            installation=installation, repository_id=1, full_name="acme/api"
        )
        project = Project.objects.create(name="P", identifier="PROJ", workspace=workspace)
        issue = Issue.objects.create(name="Login", project=project, workspace=workspace)
        link = IssueDevelopmentLink.objects.create(
            issue=issue,
            project=project,
            kind="branch",
            repository=repository,
            repository_full_name="acme/api",
            external_id="PROJ-1",
        )

        response = session_client.delete(f"/api/workspaces/{workspace.slug}/github/installation/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not WorkspaceGitHubInstallation.all_objects.exists()
        link.refresh_from_db()
        assert link.repository is None

    def test_sync_refetches_repositories(self, session_client, github_app, workspace):
        installation = _installation(workspace)
        WorkspaceGitHubRepository.objects.create(installation=installation, repository_id=1, full_name="acme/old")
        with (
            patch(
                "plane.utils.github_app.get_installation",
                return_value={"id": 555, "account": {"login": "acme", "type": "Organization"}},
            ),
            patch(
                "plane.utils.github_app.list_installation_repositories",
                return_value=[{"id": 2, "full_name": "acme/new", "html_url": "https://github.com/acme/new"}],
            ),
        ):
            response = session_client.post(f"/api/workspaces/{workspace.slug}/github/installation/sync/")
        assert response.status_code == status.HTTP_200_OK
        assert [repo["full_name"] for repo in response.data["repositories"]] == ["acme/new"]
        assert response.data["account_type"] == "Organization"


# ---------------------------------------------------------------------------
# Setup callback
# ---------------------------------------------------------------------------


def _state(workspace, user, salt=STATE_SALT):
    return signing.dumps({"w": str(workspace.id), "u": str(user.id)}, salt=salt)


def _github_installation(installation_id=555, created_minutes_ago=1, login="acme"):
    created_at = (timezone.now() - timedelta(minutes=created_minutes_ago)).isoformat()
    return {
        "id": installation_id,
        "account": {"login": login, "type": "Organization", "avatar_url": "https://avatars.example/acme"},
        "repository_selection": "selected",
        "created_at": created_at,
        "suspended_at": None,
    }


def _callback(client, **params):
    return client.get(CALLBACK_URL, params)


def _query(response):
    return parse_qs(urlparse(response["Location"]).query)


REPOS = [{"id": 1, "full_name": "acme/api", "html_url": "https://github.com/acme/api", "private": True}]


@pytest.mark.contract
@pytest.mark.django_db
class TestSetupCallback:
    @pytest.fixture(autouse=True)
    def _github(self):
        self.github_data = _github_installation()
        with (
            patch(f"{VIEWS}.get_installation", side_effect=lambda _id: self.github_data) as lookup,
            patch("plane.utils.github_app.get_installation", side_effect=lambda _id: self.github_data),
            patch("plane.utils.github_app.list_installation_repositories", return_value=REPOS),
        ):
            self.lookup = lookup
            yield

    def test_install_links_the_installation(self, session_client, workspace, create_user):
        response = _callback(
            session_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert response.status_code == status.HTTP_302_FOUND
        assert urlparse(response["Location"]).path == f"/{workspace.slug}/settings/github"
        assert _query(response) == {"github": ["connected"]}
        installation = WorkspaceGitHubInstallation.objects.get(installation_id=555)
        assert installation.workspace_id == workspace.id
        assert (installation.account_login, installation.account_type) == ("acme", "Organization")
        assert installation.installed_by_id == create_user.id
        assert list(installation.repositories.values_list("full_name", flat=True)) == ["acme/api"]

    # an empty state is no state: see test_install_without_state_issues_a_picker_token
    @pytest.mark.parametrize("state", ["garbage", "abc:def"])
    def test_bad_state(self, session_client, workspace, state):
        response = _callback(session_client, installation_id="555", setup_action="install", state=state)
        assert _query(response)["github_error"] == ["invalid_state"]
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_state_signed_for_another_flow(self, session_client, workspace, create_user):
        state = _state(workspace, create_user, salt="another-salt")
        response = _callback(session_client, installation_id="555", setup_action="install", state=state)
        assert _query(response)["github_error"] == ["invalid_state"]

    def test_expired_state(self, session_client, workspace, create_user):
        state = _state(workspace, create_user)
        later = timezone.now() + timedelta(minutes=31)
        with patch("django.core.signing.time.time", return_value=later.timestamp()):
            response = _callback(session_client, installation_id="555", setup_action="install", state=state)
        assert _query(response)["github_error"] == ["expired_state"]
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_wrong_user(self, workspace, create_user):
        other = _client(_user("other-admin@example.com", workspace, ADMIN))
        response = _callback(other, installation_id="555", setup_action="install", state=_state(workspace, create_user))
        assert _query(response)["github_error"] == ["wrong_user"]
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_anonymous(self, api_client, workspace, create_user):
        response = _callback(
            api_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["wrong_user"]

    def test_no_longer_admin(self, workspace):
        user = _user("member@example.com", workspace, MEMBER)
        response = _callback(
            _client(user), installation_id="555", setup_action="install", state=_state(workspace, user)
        )
        assert _query(response)["github_error"] == ["not_admin"]
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_installation_linked_to_another_workspace(self, session_client, workspace, create_user):
        other = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        _installation(other)
        response = _callback(
            session_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["installation_linked_elsewhere"]
        assert WorkspaceGitHubInstallation.objects.get(installation_id=555).workspace_id == other.id

    def test_old_installation_cannot_be_claimed(self, session_client, workspace, create_user):
        self.github_data = _github_installation(created_minutes_ago=16)
        response = _callback(
            session_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["installation_too_old"]
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_unknown_installation_on_github(self, session_client, workspace, create_user):
        self.github_data = None
        response = _callback(
            session_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["installation_not_found"]

    def test_update_requires_an_installation_of_this_workspace(self, session_client, workspace, create_user):
        response = _callback(
            session_client, installation_id="555", setup_action="update", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["installation_not_linked"]

        other = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        WorkspaceMember.objects.create(workspace=other, member=create_user, role=ADMIN)
        _installation(other)
        response = _callback(
            session_client, installation_id="555", setup_action="update", state=_state(workspace, create_user)
        )
        assert _query(response)["github_error"] == ["installation_linked_elsewhere"]

    def test_update_refreshes_an_old_installation_of_this_workspace(self, session_client, workspace, create_user):
        _installation(workspace)
        self.github_data = _github_installation(created_minutes_ago=60 * 24, login="acme-renamed")
        response = _callback(
            session_client, installation_id="555", setup_action="update", state=_state(workspace, create_user)
        )
        assert _query(response) == {"github": ["connected"]}
        installation = WorkspaceGitHubInstallation.objects.get(installation_id=555)
        assert installation.account_login == "acme-renamed"
        assert list(installation.repositories.values_list("full_name", flat=True)) == ["acme/api"]

    def test_update_without_state_uses_the_linked_workspace(self, session_client, workspace, create_user):
        _installation(workspace)
        response = _callback(session_client, installation_id="555", setup_action="update")
        assert urlparse(response["Location"]).path == f"/{workspace.slug}/settings/github"
        assert _query(response) == {"github": ["connected"]}

        # ...but only for admins of that workspace
        member = _user("member@example.com", workspace, MEMBER)
        response = _callback(_client(member), installation_id="555", setup_action="update")
        assert _query(response)["github_error"] == ["not_admin"]

    def test_install_without_state_issues_a_picker_token(self, session_client, workspace, create_user):
        response = _callback(session_client, installation_id="555", setup_action="install")
        assert response.status_code == status.HTTP_302_FOUND
        assert urlparse(response["Location"]).path == PICKER_PATH
        token = _query(response)["token"][0]
        payload = signing.loads(token, salt=PENDING_SALT)
        assert payload["i"] == 555
        assert payload["u"] == str(create_user.id)
        assert payload["a"]["login"] == "acme"
        # nothing is linked until the user picks the workspace
        assert not WorkspaceGitHubInstallation.objects.exists()
        self.lookup.assert_called_once_with(555)

    def test_install_without_state_signed_out_goes_to_sign_in(self, api_client, workspace):
        response = _callback(api_client, installation_id="555", setup_action="install")
        location = urlparse(response["Location"])
        assert location.path == "/"
        assert parse_qs(location.query)["next_path"] == [f"{PICKER_PATH}?installation_id=555"]
        self.lookup.assert_not_called()

    def test_install_without_state_of_an_old_installation(self, session_client, workspace):
        self.github_data = _github_installation(created_minutes_ago=16)
        response = _callback(session_client, installation_id="555", setup_action="install")
        assert urlparse(response["Location"]).path == PICKER_PATH
        assert _query(response) == {"github_error": ["installation_too_old"]}

    def test_install_without_state_of_an_unknown_installation(self, session_client, workspace):
        self.github_data = None
        response = _callback(session_client, installation_id="555", setup_action="install")
        assert _query(response) == {"github_error": ["installation_not_found"]}

    def test_install_without_state_linked_elsewhere(self, session_client, workspace, create_user):
        other_owner = User.objects.create(email="owner@example.com", username=uuid4().hex)
        other = Workspace.objects.create(name="Other", slug="other-ws", owner=other_owner)
        _installation(other)
        response = _callback(session_client, installation_id="555", setup_action="install")
        # the other workspace's slug isn't revealed
        assert urlparse(response["Location"]).path == PICKER_PATH
        assert _query(response) == {"github_error": ["installation_linked_elsewhere"]}
        assert WorkspaceGitHubInstallation.objects.get(installation_id=555).workspace_id == other.id

    def test_install_without_state_already_linked_here_refreshes(self, session_client, workspace):
        _installation(workspace)
        self.github_data = _github_installation(created_minutes_ago=60, login="acme-renamed")
        response = _callback(session_client, installation_id="555", setup_action="install")
        assert urlparse(response["Location"]).path == f"/{workspace.slug}/settings/github"
        assert _query(response) == {"github": ["connected"]}
        assert WorkspaceGitHubInstallation.objects.get(installation_id=555).account_login == "acme-renamed"

    def test_request_without_state(self, session_client, workspace):
        response = _callback(session_client, setup_action="request")
        assert _query(response) == {"github_error": ["install_requested"]}

    def test_new_installation_replaces_the_previous_one(self, session_client, workspace, create_user):
        _installation(workspace, installation_id=111)
        response = _callback(
            session_client, installation_id="555", setup_action="install", state=_state(workspace, create_user)
        )
        assert _query(response) == {"github": ["connected"]}
        assert list(WorkspaceGitHubInstallation.objects.values_list("installation_id", flat=True)) == [555]


# ---------------------------------------------------------------------------
# Workspace picker of an installation made straight from GitHub
# ---------------------------------------------------------------------------


def _pending_token(user, installation_id=555, salt=PENDING_SALT):
    return signing.dumps(
        {"i": installation_id, "u": str(user.id), "a": {"login": "acme", "type": "Organization", "avatar_url": ""}},
        salt=salt,
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestPendingInstallation:
    @pytest.fixture(autouse=True)
    def _github(self):
        self.github_data = _github_installation()
        with (
            patch(f"{VIEWS}.get_installation", side_effect=lambda _id: self.github_data) as lookup,
            patch("plane.utils.github_app.get_installation", side_effect=lambda _id: self.github_data),
            patch("plane.utils.github_app.list_installation_repositories", return_value=REPOS),
        ):
            self.lookup = lookup
            yield

    def test_callback_token_round_trip(self, session_client, workspace, create_user):
        """No-state install → picker token → the admin confirms a workspace → linked and synced."""
        response = _callback(session_client, installation_id="555", setup_action="install")
        token = _query(response)["token"][0]

        response = session_client.get(PENDING_URL, {"token": token})
        assert response.status_code == status.HTTP_200_OK
        assert response.data["account_login"] == "acme"
        assert [w["slug"] for w in response.data["workspaces"]] == [workspace.slug]

        response = session_client.post(PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert response.data == {"workspace_slug": workspace.slug, "sync_failed": False}
        installation = WorkspaceGitHubInstallation.objects.get(installation_id=555)
        assert installation.workspace_id == workspace.id
        assert installation.installed_by_id == create_user.id
        assert list(installation.repositories.values_list("full_name", flat=True)) == ["acme/api"]

    def test_lists_only_workspaces_the_user_admins(self, session_client, workspace, create_user):
        member_of = Workspace.objects.create(name="Member", slug="member-ws", owner=create_user)
        WorkspaceMember.objects.create(workspace=member_of, member=create_user, role=MEMBER)
        also_admin = Workspace.objects.create(name="Another", slug="another-ws", owner=create_user)
        WorkspaceMember.objects.create(workspace=also_admin, member=create_user, role=ADMIN)
        response = session_client.get(PENDING_URL, {"token": _pending_token(create_user)})
        assert [w["slug"] for w in response.data["workspaces"]] == ["another-ws", workspace.slug]

    def test_user_who_admins_no_workspace_gets_an_empty_list(self, workspace):
        member = _user("member@example.com", workspace, MEMBER)
        response = _client(member).get(PENDING_URL, {"token": _pending_token(member)})
        assert response.status_code == status.HTTP_200_OK
        assert response.data["workspaces"] == []

    def test_confirm_requires_an_admin_of_that_workspace(self, workspace, create_user):
        member = _user("member@example.com", workspace, MEMBER)
        response = _client(member).post(
            PENDING_URL, {"token": _pending_token(member), "workspace_slug": workspace.slug}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data == {"error": "not_admin"}

        # an admin elsewhere can't pick a workspace they don't belong to
        other = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        outsider = _user("outsider@example.com", other, ADMIN)
        response = _client(outsider).post(
            PENDING_URL, {"token": _pending_token(outsider), "workspace_slug": workspace.slug}, format="json"
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not WorkspaceGitHubInstallation.objects.exists()
        self.lookup.assert_not_called()

    def test_token_of_another_user_is_rejected(self, session_client, workspace, create_user):
        other = _user("other-admin@example.com", workspace, ADMIN)
        token = _pending_token(other)
        assert session_client.get(PENDING_URL, {"token": token}).data == {"error": "invalid_token"}
        response = session_client.post(PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {"error": "invalid_token"}
        assert not WorkspaceGitHubInstallation.objects.exists()

    @pytest.mark.parametrize("token", ["", "garbage", "abc:def"])
    def test_bad_token(self, session_client, workspace, token):
        response = session_client.post(PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json")
        assert response.data == {"error": "invalid_token"}

    def test_token_signed_for_another_flow(self, session_client, workspace, create_user):
        # e.g. a connect state, whose salt differs
        token = _pending_token(create_user, salt=STATE_SALT)
        response = session_client.post(PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json")
        assert response.data == {"error": "invalid_token"}

    def test_expired_token(self, session_client, workspace, create_user):
        token = _pending_token(create_user)
        later = timezone.now() + timedelta(minutes=16)
        with patch("django.core.signing.time.time", return_value=later.timestamp()):
            response = session_client.post(
                PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json"
            )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {"error": "expired_token"}
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_installation_too_old(self, session_client, workspace, create_user):
        # the callback refuses it already; the confirm step checks GitHub again
        self.github_data = _github_installation(created_minutes_ago=31)
        response = session_client.post(
            PENDING_URL, {"token": _pending_token(create_user), "workspace_slug": workspace.slug}, format="json"
        )
        assert response.data == {"error": "installation_too_old"}
        assert not WorkspaceGitHubInstallation.objects.exists()

    def test_installation_linked_elsewhere(self, session_client, workspace, create_user):
        other = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        _installation(other)
        token = _pending_token(create_user)
        assert session_client.get(PENDING_URL, {"token": token}).status_code == status.HTTP_409_CONFLICT
        response = session_client.post(PENDING_URL, {"token": token, "workspace_slug": workspace.slug}, format="json")
        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.data == {"error": "installation_linked_elsewhere"}
        assert WorkspaceGitHubInstallation.objects.get(installation_id=555).workspace_id == other.id

    def test_unknown_installation_on_github(self, session_client, workspace, create_user):
        self.github_data = None
        response = session_client.post(
            PENDING_URL, {"token": _pending_token(create_user), "workspace_slug": workspace.slug}, format="json"
        )
        assert response.data == {"error": "installation_not_found"}

    def test_signed_out(self, api_client, workspace, create_user):
        response = api_client.get(PENDING_URL, {"token": _pending_token(create_user)})
        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


# ---------------------------------------------------------------------------
# Development endpoint
# ---------------------------------------------------------------------------


@pytest.mark.contract
@pytest.mark.django_db
class TestDevelopmentEndpoint:
    @pytest.fixture
    def project(self, workspace, create_user):
        project = Project.objects.create(name="P", identifier="PROJ", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=ADMIN)
        return project

    @pytest.fixture
    def issue(self, project, workspace):
        return Issue.objects.create(name="Corrigir ação do login", project=project, workspace=workspace)

    def _url(self, workspace, project, issue):
        return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/development/"

    def _link(self, issue, kind, external_id, minutes_ago=0, **extra):
        return IssueDevelopmentLink.objects.create(
            issue=issue,
            project=issue.project,
            kind=kind,
            repository_full_name="acme/api",
            external_id=external_id,
            occurred_at=timezone.now() - timedelta(minutes=minutes_ago),
            **extra,
        )

    def test_lists_links_newest_first(self, workspace, project, issue):
        _installation(workspace)
        self._link(issue, "pull_request", "1", minutes_ago=10, state="merged")
        self._link(issue, "pull_request", "2", minutes_ago=1, state="open")
        self._link(issue, "branch", "PROJ-1-login", state="active", title="PROJ-1-login")
        for n in range(55):
            self._link(issue, "commit", f"{n:040x}", minutes_ago=n)

        member = _user("member@example.com", workspace, MEMBER)
        ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=MEMBER)
        response = _client(member).get(self._url(workspace, project, issue))
        assert response.status_code == status.HTTP_200_OK
        data = response.data
        assert data["is_connected"] is True
        assert data["suggested_branch_name"] == "PROJ-1-corrigir-acao-do-login"
        assert [pr["external_id"] for pr in data["pull_requests"]] == ["2", "1"]
        assert [branch["title"] for branch in data["branches"]] == ["PROJ-1-login"]
        assert len(data["commits"]) == 50
        assert data["commits_count"] == 55
        assert data["commits"][0]["external_id"] == f"{0:040x}"

    def test_not_connected_and_empty(self, session_client, workspace, project, issue):
        data = session_client.get(self._url(workspace, project, issue)).data
        assert data["is_connected"] is False
        assert (data["branches"], data["commits"], data["pull_requests"], data["commits_count"]) == ([], [], [], 0)

    def test_non_members_get_403(self, workspace, project, issue, create_user):
        outsider = User.objects.create(email="outsider@example.com", username=uuid4().hex)
        assert _client(outsider).get(self._url(workspace, project, issue)).status_code == status.HTTP_403_FORBIDDEN
        # a workspace member outside the project
        member = _user("member@example.com", workspace, MEMBER)
        assert _client(member).get(self._url(workspace, project, issue)).status_code == status.HTTP_403_FORBIDDEN

    def test_issue_of_another_project_is_404(self, session_client, workspace, project, issue):
        other_project = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        response = session_client.get(self._url(workspace, other_project, issue))
        # not a member of the other project
        assert response.status_code == status.HTTP_403_FORBIDDEN
        ProjectMember.objects.create(
            project=other_project, member=issue.project.workspace.owner, workspace=workspace, role=ADMIN
        )
        response = session_client.get(self._url(workspace, other_project, issue))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_restricted_guest_only_sees_own_work_items(self, workspace, project, issue):
        guest = _user("guest@example.com", workspace, GUEST)
        ProjectMember.objects.create(project=project, member=guest, workspace=workspace, role=GUEST)
        response = _client(guest).get(self._url(workspace, project, issue))
        assert response.status_code == status.HTTP_403_FORBIDDEN
