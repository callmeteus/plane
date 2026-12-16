# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the plugin API: instance (God Mode), workspace and project endpoints and their permissions."""

import json
import uuid
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import InstancePlugin, PluginSyncRun, ProjectPluginLink, User, WorkspacePlugin
from plane.license.models import Instance, InstanceAdmin
from plane.license.utils.encryption import decrypt_data
from plane.plugins import tasks
from plane.plugins.config import SECRET_MASK
from plane.tests.automation_helpers import ADMIN, GUEST, MEMBER, add_member, make_project, make_states, make_user

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def env(workspace, create_user, mock_celery):
    cache.clear()
    instance, _ = Instance.objects.update_or_create(
        id=uuid.uuid4(),
        defaults={
            "instance_name": "Test",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    god = User.objects.create(email="god@plane.so", username="god")
    InstanceAdmin.objects.create(user=god, instance=instance, role=20)
    project = make_project(workspace, create_user, "EX")
    states = make_states(project)
    member = make_user(workspace, role=MEMBER)
    add_member(project, member, role=MEMBER)
    guest = make_user(workspace, role=GUEST)
    add_member(project, guest, role=GUEST)
    project_admin = make_user(workspace, role=MEMBER)
    add_member(project, project_admin, role=ADMIN)
    slug = workspace.slug
    yield {
        "workspace": workspace,
        "project": project,
        "states": states,
        "god": god,
        "admin": create_user,
        "member": member,
        "guest": guest,
        "project_admin": project_admin,
        "ws_url": f"/api/workspaces/{slug}/plugins/",
        "project_url": f"/api/workspaces/{slug}/projects/{project.id}/plugins/",
    }
    cache.clear()


def _enable_instance(env):
    response = _client(env["god"]).patch("/api/instances/plugins/example/", {"is_enabled": True}, format="json")
    assert response.status_code == 200, response.data


def _enable_workspace(env, token="tok"):
    response = _client(env["admin"]).patch(
        f"{env['ws_url']}example/",
        {"is_enabled": True, "settings": {"api_token": token, "base_url": "https://ex.example.com"}},
        format="json",
    )
    assert response.status_code == 200, response.data
    return response


class TestInstancePlugins:
    def test_list_and_toggle(self, env):
        god = _client(env["god"])
        response = god.get("/api/instances/plugins/")
        assert response.status_code == 200
        example = next(p for p in response.data if p["id"] == "example")
        assert example["is_enabled"] is False and example["capabilities"] == ["importer"]
        assert example["workspace_settings_schema"][1]["kind"] == "secret"

        _enable_instance(env)
        assert InstancePlugin.objects.get(plugin_id="example").is_enabled
        response = god.patch("/api/instances/plugins/example/", {"is_enabled": False}, format="json")
        assert response.data["is_enabled"] is False
        assert god.patch("/api/instances/plugins/example/", {"is_enabled": "yes"}, format="json").status_code == 400
        assert god.patch("/api/instances/plugins/nope/", {"is_enabled": True}, format="json").status_code == 404

    def test_only_instance_admins(self, env):
        for user in (env["admin"], env["member"]):
            client = _client(user)
            assert client.get("/api/instances/plugins/").status_code == 403
            assert (
                client.patch("/api/instances/plugins/example/", {"is_enabled": True}, format="json").status_code == 403
            )
        assert APIClient().get("/api/instances/plugins/").status_code in (401, 403)
        for user in (env["admin"], env["member"]):
            client = _client(user)
            assert client.get("/api/instances/plugins/example/").status_code == 403
            assert client.get("/api/instances/plugins/example/workspaces/").status_code == 403
            body = {"settings": {"import_comments": False}}
            assert client.patch("/api/instances/plugins/example/", body, format="json").status_code == 403

    def test_instance_options(self, env):
        god = _client(env["god"])
        response = god.get("/api/instances/plugins/example/")
        assert response.status_code == 200
        assert response.data["is_enabled"] is False and response.data["secrets_set"] == []
        keys = [f["key"] for f in response.data["instance_settings_schema"]]
        assert keys == [
            "instance_token",
            "default_sync_interval_minutes",
            "import_comments",
            "import_attachments",
            "max_attachment_size_mb",
        ]
        # defaults until saved
        assert response.data["settings"] == {
            "instance_token": "",
            "default_sync_interval_minutes": 15,
            "import_comments": True,
            "import_attachments": True,
            "max_attachment_size_mb": 25,
        }
        assert god.get("/api/instances/plugins/nope/").status_code == 404

        body = {"settings": {"instance_token": "t0k3n", "import_attachments": False, "max_attachment_size_mb": 50}}
        response = god.patch("/api/instances/plugins/example/", body, format="json")
        assert response.status_code == 200, response.data
        assert response.data["settings"]["instance_token"] == SECRET_MASK
        assert response.data["secrets_set"] == ["instance_token"]
        assert response.data["settings"]["import_attachments"] is False
        assert response.data["is_enabled"] is False  # settings alone don't enable it
        assert "t0k3n" not in json.dumps(response.data, default=str)
        row = InstancePlugin.objects.get(plugin_id="example")
        assert decrypt_data(row.settings["instance_token"]) == "t0k3n"

        # the mask keeps the secret; missing keys keep their value
        body = {"is_enabled": True, "settings": {"instance_token": SECRET_MASK, "import_comments": False}}
        response = god.patch("/api/instances/plugins/example/", body, format="json")
        assert response.status_code == 200 and response.data["is_enabled"] is True
        row.refresh_from_db()
        assert decrypt_data(row.settings["instance_token"]) == "t0k3n"
        assert row.settings["import_attachments"] is False and row.settings["import_comments"] is False
        assert row.settings["max_attachment_size_mb"] == 50

        for bad in ({"default_sync_interval_minutes": 1}, {"max_attachment_size_mb": 101}, {"import_comments": "x"}):
            response = god.patch("/api/instances/plugins/example/", {"settings": bad}, format="json")
            assert response.status_code == 400 and set(bad) <= set(response.data["fields"])
        assert god.patch("/api/instances/plugins/example/", {}, format="json").status_code == 400

    def test_workspaces_overview(self, env, create_user):
        from plane.db.models import Workspace

        god = _client(env["god"])
        other = Workspace.objects.create(name="Another", slug="another-ws", owner=create_user)
        _enable_instance(env)
        _enable_workspace(env)
        # a failed then a successful connection test is remembered
        admin = _client(env["admin"])
        test_url = f"{env['ws_url']}example/test/"
        assert admin.post(test_url, {"settings": {"api_token": "invalid"}}, format="json").status_code == 400
        row = WorkspacePlugin.objects.get(workspace=env["workspace"], plugin_id="example")
        assert row.last_test_ok is False and row.last_test_message == "The token was rejected."
        assert admin.post(test_url, {}, format="json").status_code == 200
        row.refresh_from_db()
        assert row.last_test_ok is True and row.last_tested_at is not None
        assert admin.get(f"{env['ws_url']}example/").data["last_test"]["ok"] is True

        link = ProjectPluginLink.objects.create(
            workspace=env["workspace"],
            project=env["project"],
            plugin_id="example",
            settings={"board": "board-1"},
            status=ProjectPluginLink.STATUS_PARTIAL,
            last_sync_at=timezone.now(),
        )
        for run_status in (PluginSyncRun.STATUS_ERROR, PluginSyncRun.STATUS_PARTIAL, PluginSyncRun.STATUS_SUCCESS):
            PluginSyncRun.objects.create(
                link=link,
                workspace=env["workspace"],
                project=env["project"],
                plugin_id="example",
                started_at=timezone.now(),
                status=run_status,
            )
        # older than 24 hours: not counted
        PluginSyncRun.objects.create(
            link=link,
            workspace=env["workspace"],
            project=env["project"],
            plugin_id="example",
            started_at=timezone.now() - timedelta(hours=25),
            status=PluginSyncRun.STATUS_ERROR,
        )

        response = god.get("/api/instances/plugins/example/workspaces/")
        assert response.status_code == 200
        by_slug = {w["slug"]: w for w in response.data}
        assert response.data[0]["slug"] == env["workspace"].slug  # workspaces using it come first
        used = by_slug[env["workspace"].slug]
        assert used["is_enabled"] is True and used["is_configured"] is True
        assert used["last_test"]["ok"] is True and used["last_test"]["message"] == "Connected as Example user."
        assert used["linked_projects"] == 1
        assert used["last_sync_status"] == "partial" and used["last_sync_at"] is not None
        assert used["errors_24h"] == 2
        unused = by_slug[other.slug]
        assert unused == {
            "id": str(other.id),
            "slug": "another-ws",
            "name": "Another",
            "is_enabled": False,
            "is_configured": False,
            "last_test": None,
            "linked_projects": 0,
            "last_sync_at": None,
            "last_sync_status": None,
            "errors_24h": 0,
        }
        assert god.get("/api/instances/plugins/nope/workspaces/").status_code == 404

    def test_links_use_the_instance_default_interval(self, env):
        _enable_instance(env)
        _enable_workspace(env)
        god = _client(env["god"])
        body = {"settings": {"default_sync_interval_minutes": 45}}
        assert god.patch("/api/instances/plugins/example/", body, format="json").status_code == 200
        url = f"{env['project_url']}example/"
        admin = _client(env["project_admin"])
        with patch.object(tasks.sync_project_plugin, "delay"):
            response = admin.put(url, {"settings": {"board": "board-1"}}, format="json")
        assert response.status_code == 201, response.data
        assert response.data["link"]["sync_interval_minutes"] == 45
        response = admin.put(url, {"settings": {"sync_interval_minutes": 20}}, format="json")
        assert response.data["link"]["sync_interval_minutes"] == 20


class TestWorkspacePlugins:
    def test_only_instance_enabled_plugins_are_listed(self, env):
        admin = _client(env["admin"])
        assert admin.get(env["ws_url"]).data == []
        assert admin.get(f"{env['ws_url']}example/").status_code == 404
        _enable_instance(env)
        listed = admin.get(env["ws_url"]).data
        assert [p["id"] for p in listed] == ["example"]
        assert listed[0]["is_enabled"] is False and listed[0]["is_configured"] is False

    def test_settings_are_encrypted_masked_and_kept(self, env):
        _enable_instance(env)
        admin = _client(env["admin"])
        # can't enable without the required settings
        response = admin.patch(f"{env['ws_url']}example/", {"is_enabled": True}, format="json")
        assert response.status_code == 400 and "api_token" in response.data["fields"]

        response = _enable_workspace(env, token="s3cret")
        assert response.data["settings"]["api_token"] == SECRET_MASK
        assert response.data["secrets_set"] == ["api_token"]
        row = WorkspacePlugin.objects.get(workspace=env["workspace"], plugin_id="example")
        assert row.settings["api_token"] != "s3cret" and decrypt_data(row.settings["api_token"]) == "s3cret"

        # sending the mask back keeps the secret
        response = admin.patch(
            f"{env['ws_url']}example/",
            {"settings": {"api_token": SECRET_MASK, "base_url": "https://other.example.com"}},
            format="json",
        )
        assert response.status_code == 200
        row.refresh_from_db()
        assert decrypt_data(row.settings["api_token"]) == "s3cret"
        assert row.settings["base_url"] == "https://other.example.com"

        # members read without secrets
        member_view = _client(env["member"]).get(f"{env['ws_url']}example/").data
        assert member_view["settings"]["api_token"] == SECRET_MASK and member_view["can_edit"] is False
        assert "s3cret" not in json.dumps(member_view, default=str)

        response = admin.patch(f"{env['ws_url']}example/", {"settings": {"base_url": "ftp://x"}}, format="json")
        assert response.status_code == 400 and "base_url" in response.data["fields"]

    def test_connection_test(self, env):
        _enable_instance(env)
        admin = _client(env["admin"])
        url = f"{env['ws_url']}example/test/"
        assert admin.post(url, {}, format="json").status_code == 400  # nothing saved yet
        response = admin.post(url, {"settings": {"api_token": "typed"}}, format="json")
        assert response.status_code == 200 and response.data == {"ok": True, "message": "Connected as Example user."}
        response = admin.post(url, {"settings": {"api_token": "invalid"}}, format="json")
        assert response.status_code == 400 and response.data["ok"] is False
        _enable_workspace(env)
        assert admin.post(url, {"settings": {"api_token": SECRET_MASK}}, format="json").status_code == 200

    def test_options(self, env):
        _enable_instance(env)
        _enable_workspace(env)
        url = f"{env['ws_url']}example/options/boards/"
        response = _client(env["member"]).get(url, {"q": "mob"})
        assert response.status_code == 200
        assert response.data == [{"value": "board-2", "label": "Mobile app", "description": "iOS and Android"}]
        assert _client(env["member"]).get(f"{env['ws_url']}example/options/nope/").status_code == 404
        assert _client(env["guest"]).get(url).status_code == 403

    def test_permissions(self, env):
        _enable_instance(env)
        member, guest = _client(env["member"]), _client(env["guest"])
        body = {"is_enabled": True, "settings": {"api_token": "x"}}
        assert member.get(env["ws_url"]).status_code == 200
        assert member.patch(f"{env['ws_url']}example/", body, format="json").status_code == 403
        assert member.post(f"{env['ws_url']}example/test/", {}, format="json").status_code == 403
        assert guest.get(env["ws_url"]).status_code == 403
        assert guest.get(f"{env['ws_url']}example/").status_code == 403


class TestProjectPlugins:
    def _link(self, env, client=None, **settings):
        body = {"settings": {"board": "board-1", **settings}}
        return (client or _client(env["project_admin"])).put(f"{env['project_url']}example/", body, format="json")

    def test_only_workspace_admins_turn_on_member_creation(self, env):
        from plane.plugins.example.plugin import ExamplePlugin
        from plane.plugins.importer import create_members_field

        _enable_instance(env)
        _enable_workspace(env)
        schema = [*ExamplePlugin.project_settings_schema, create_members_field()]
        with (
            patch.object(ExamplePlugin, "project_settings_schema", schema),
            patch.object(tasks.sync_project_plugin, "delay"),
        ):
            # a project admin who is not a workspace admin: stored off, whatever was sent or the default says
            response = self._link(env)
            assert response.status_code == 201, response.data
            assert response.data["link"]["settings"]["create_members"] is False
            assert self._link(env, create_members=True).data["link"]["settings"]["create_members"] is False
            assert ProjectPluginLink.objects.get(project=env["project"]).settings["create_members"] is False

            # a workspace admin turns it on; the project admin can then keep it or turn it off
            admin = _client(env["admin"])
            response = self._link(env, client=admin, create_members=True)
            assert response.data["link"]["settings"]["create_members"] is True
            assert self._link(env, archive_deleted=True).data["link"]["settings"]["create_members"] is True
            assert self._link(env, create_members=False).data["link"]["settings"]["create_members"] is False

            # a new link by a workspace admin gets the default (on); an old link without the key shows off
            ProjectPluginLink.objects.filter(project=env["project"]).delete(soft=False)
            assert self._link(env, client=admin).data["link"]["settings"]["create_members"] is True
            link = ProjectPluginLink.objects.get(project=env["project"])
            link.settings = {k: v for k, v in link.settings.items() if k != "create_members"}
            link.save()
            listed = _client(env["member"]).get(f"{env['project_url']}example/").data
            assert listed["link"]["settings"]["create_members"] is False

    def test_link_lifecycle(self, env):
        _enable_instance(env)
        listed = _client(env["member"]).get(env["project_url"]).data
        assert listed[0]["workspace_enabled"] is False and listed[0]["link"] is None
        # the workspace must enable it first
        assert self._link(env).status_code == 404
        _enable_workspace(env)

        with (
            patch.object(tasks.sync_project_plugin, "delay") as delay,
            patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn()),
        ):
            response = self._link(env, status_map={"s1": str(env["states"]["todo"].id)})
        assert response.status_code == 201, response.data
        link = response.data["link"]
        assert link["settings"]["board"] == "board-1" and link["settings"]["epic_mode"] == "parent"
        assert link["sync_interval_minutes"] == 15
        delay.assert_called_once()  # the first import starts right away

        response = self._link(env, sync_interval_minutes=30, archive_deleted=True)
        assert response.status_code == 200
        row = ProjectPluginLink.objects.get(project=env["project"])
        assert row.sync_interval_minutes == 30 and row.settings["archive_deleted"] is True
        assert row.settings["status_map"] == {"s1": str(env["states"]["todo"].id)}

        assert self._link(env, board="nope").status_code == 400
        assert self._link(env, status_map={"s1": str(uuid.uuid4())}).status_code == 400
        assert self._link(env, sync_interval_minutes=1).status_code == 400

        assert _client(env["member"]).get(f"{env['project_url']}example/").data["link"]["id"] == str(row.id)

        response = _client(env["project_admin"]).delete(f"{env['project_url']}example/")
        assert response.status_code == 204
        assert not ProjectPluginLink.all_objects.filter(project=env["project"]).exists()

    def test_statuses_sync_and_runs(self, env):
        _enable_instance(env)
        _enable_workspace(env)
        data = {"statuses": [{"id": "s1", "name": "To Do", "category": "unstarted"}], "items": []}
        self._link(env, data=json.dumps(data))
        member = _client(env["member"])
        response = member.get(f"{env['project_url']}example/statuses/")
        assert response.status_code == 200
        assert response.data == [{"id": "s1", "name": "To Do", "category": "unstarted"}]

        admin = _client(env["project_admin"])
        with patch.object(tasks.sync_project_plugin, "delay") as delay:
            assert admin.post(f"{env['project_url']}example/sync/").status_code == 202
            delay.assert_called_once()
            link = ProjectPluginLink.objects.get(project=env["project"])
            assert tasks.acquire_lock(link.id)
            assert admin.post(f"{env['project_url']}example/sync/").status_code == 409
            tasks.release_lock(link.id)

        for i in range(3):
            PluginSyncRun.objects.create(
                link=link,
                workspace=env["workspace"],
                project=env["project"],
                plugin_id="example",
                started_at=timezone.now(),
                status=PluginSyncRun.STATUS_SUCCESS,
                created_count=i,
            )
        response = member.get(f"{env['project_url']}example/runs/", {"per_page": 2})
        assert response.status_code == 200
        assert response.data["total"] == 3 and len(response.data["results"]) == 2

    def test_permissions(self, env):
        _enable_instance(env)
        _enable_workspace(env)
        member, guest = _client(env["member"]), _client(env["guest"])
        assert member.get(env["project_url"]).status_code == 200
        assert self._link(env, client=member).status_code == 403
        assert member.post(f"{env['project_url']}example/sync/").status_code == 403
        assert member.delete(f"{env['project_url']}example/").status_code == 403
        assert guest.get(env["project_url"]).status_code == 403
        assert guest.get(f"{env['project_url']}example/runs/").status_code == 403
        # workspace admins who are project members can edit
        assert self._link(env, client=_client(env["admin"])).status_code == 201
