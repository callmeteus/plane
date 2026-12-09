# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the automation rules API (project and workspace scope), the catalog and manual runs."""

from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.conf import settings
from rest_framework import status
from rest_framework.test import APIClient

from plane.bgtasks.automation_task import automation_dispatch
from plane.db.management.commands.makemigrations import parse
from plane.db.models import AutomationRule, AutomationRun, Workspace
from plane.tests.automation_helpers import (
    ADMIN,
    GUEST,
    MEMBER,
    add_member,
    make_issue,
    make_project,
    make_rule,
    make_states,
    make_user,
)

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def env(workspace, create_user, mock_celery):
    project = make_project(workspace, create_user, "WEB")
    states = make_states(project)
    issue = make_issue(project, states["todo"])
    member = make_user(workspace, role=MEMBER)
    add_member(project, member, role=MEMBER)
    guest = make_user(workspace, role=GUEST)
    add_member(project, guest, role=GUEST)
    project_admin = make_user(workspace, role=MEMBER)
    add_member(project, project_admin, role=ADMIN)
    outsider = make_user(workspace, role=MEMBER)  # workspace member, not in the project
    return {
        "workspace": workspace,
        "project": project,
        "states": states,
        "issue": issue,
        "admin": create_user,
        "member": member,
        "guest": guest,
        "project_admin": project_admin,
        "outsider": outsider,
        "project_url": f"/api/workspaces/{workspace.slug}/projects/{project.id}/automations/",
        "workspace_url": f"/api/workspaces/{workspace.slug}/automations/",
    }


def _payload(env, **extra):
    return {
        "name": "Close on merge",
        "description": "When the PR is merged",
        "trigger": {"type": "github_pull_request_merged", "config": {"repositories": ["acme/web"]}},
        "conditions": {
            "match": "all",
            "items": [{"field": "state_group", "operator": "in", "value": ["started"]}],
        },
        "actions": [{"type": "set_state", "config": {"state_id": str(env["states"]["done"].id)}}],
        **extra,
    }


RULE_KEYS = {
    "id",
    "name",
    "description",
    "is_enabled",
    "scope",
    "project",
    "project_ids",
    "trigger",
    "conditions",
    "actions",
    "allow_automation_triggers",
    "run_as",
    "sort_order",
    "created_by",
    "created_at",
    "updated_at",
    "last_run_at",
    "last_run_status",
    "run_count",
    "next_run_at",
}


class TestProjectRules:
    def test_crud(self, env):
        client = _client(env["admin"])
        response = client.post(env["project_url"], _payload(env), format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data
        rule = response.data
        assert set(rule) == RULE_KEYS
        assert rule["scope"] == "project"
        assert rule["project"] == str(env["project"].id)
        assert rule["project_ids"] == []
        assert rule["is_enabled"] is True
        assert rule["run_as"] == "automation"
        assert rule["allow_automation_triggers"] is False
        assert rule["sort_order"] == 65535
        assert rule["created_by"] == str(env["admin"].id)
        assert rule["last_run_status"] is None and rule["run_count"] == 0
        assert rule["trigger"] == {"type": "github_pull_request_merged", "config": {"repositories": ["acme/web"]}}

        second = client.post(env["project_url"], _payload(env, name="Second"), format="json").data
        assert second["sort_order"] == 65535 + 10000

        listing = client.get(env["project_url"])
        assert listing.status_code == 200
        assert [r["id"] for r in listing.data["results"]] == [rule["id"], second["id"]]

        detail_url = f"{env['project_url']}{rule['id']}/"
        assert client.get(detail_url).data["name"] == "Close on merge"
        patched = client.patch(detail_url, {"is_enabled": False, "run_as": "owner"}, format="json")
        assert patched.status_code == 200, patched.data
        assert patched.data["is_enabled"] is False and patched.data["run_as"] == "owner"
        # the documents are kept when only switches change
        assert patched.data["actions"] == rule["actions"]

        patched = client.patch(
            detail_url, {"trigger": {"type": "manual", "config": {}}, "conditions": {"items": []}}, format="json"
        )
        assert patched.status_code == 200, patched.data
        assert patched.data["trigger"] == {"type": "manual", "config": {}}
        assert patched.data["conditions"] == {"match": "all", "items": []}

        assert client.delete(detail_url).status_code == 204
        assert client.get(detail_url).status_code == 404
        assert AutomationRule.all_objects.get(pk=rule["id"]).deleted_at is not None

    def test_validation_errors(self, env):
        client = _client(env["admin"])
        other = make_project(env["workspace"], env["admin"], "OPS")
        other_states = make_states(other)
        cases = [
            ({"trigger": {"type": "explode"}}, "trigger.type"),
            ({"conditions": {"items": [{"field": "state", "operator": "like"}]}}, "conditions.items.0.operator"),
            (
                {"actions": [{"type": "set_state", "config": {"state_id": str(other_states["done"].id)}}]},
                "actions.0.config.state_id",
            ),
            (
                {"actions": [{"type": "send_webhook", "config": {"url": "http://169.254.169.254/x"}}]},
                "actions.0.config.url",
            ),
            ({"project_ids": [str(other.id)]}, "project_ids"),
            ({"name": "  "}, "name"),
        ]
        for extra, key in cases:
            response = client.post(env["project_url"], _payload(env, **extra), format="json")
            assert response.status_code == 400, extra
            assert key in response.data, (key, response.data)

    def test_permissions(self, env):
        rule = make_rule(env["workspace"], env["project"], trigger="manual")
        detail = f"{env['project_url']}{rule.id}/"
        # project members read
        for user in ("member", "project_admin", "admin"):
            assert _client(env[user]).get(env["project_url"]).status_code == 200, user
            assert _client(env[user]).get(f"{detail}runs/").status_code == 200, user
        # guests and non-members can't
        for user in ("guest", "outsider"):
            assert _client(env[user]).get(env["project_url"]).status_code == 403, user
            assert _client(env[user]).get(f"{env['project_url']}runs/").status_code == 403, user
        # only project admins (or workspace admins in the project) write
        for user in ("member", "guest", "outsider"):
            client = _client(env[user])
            assert client.post(env["project_url"], _payload(env), format="json").status_code == 403
            assert client.patch(detail, {"name": "x"}, format="json").status_code == 403
            assert client.delete(detail).status_code == 403
            assert client.post(f"{detail}duplicate/").status_code == 403
            assert (
                client.post(f"{env['project_url']}reorder/", {"ids": [str(rule.id)]}, format="json").status_code == 403
            )
        assert _client(env["project_admin"]).patch(detail, {"name": "x"}, format="json").status_code == 200

    def test_rules_of_another_project_are_not_reachable(self, env):
        other = make_project(env["workspace"], env["admin"], "OPS")
        foreign = make_rule(env["workspace"], other, trigger="manual")
        workspace_rule = make_rule(env["workspace"], trigger="manual")
        client = _client(env["admin"])
        assert client.get(f"{env['project_url']}{foreign.id}/").status_code == 404
        assert client.get(f"{env['project_url']}{workspace_rule.id}/").status_code == 404
        assert client.patch(f"{env['project_url']}{foreign.id}/", {"name": "x"}, format="json").status_code == 404

    def test_duplicate_and_reorder(self, env):
        client = _client(env["admin"])
        a = make_rule(env["workspace"], env["project"], trigger="manual", name="A", sort_order=1)
        b = make_rule(env["workspace"], env["project"], trigger="manual", name="B", sort_order=2)
        copy = client.post(f"{env['project_url']}{a.id}/duplicate/")
        assert copy.status_code == 201
        assert copy.data["name"] == "A (copy)" and copy.data["is_enabled"] is False
        assert copy.data["id"] != str(a.id) and copy.data["run_count"] == 0

        ids = [copy.data["id"], str(b.id), str(a.id)]
        response = client.post(f"{env['project_url']}reorder/", {"ids": ids}, format="json")
        assert response.status_code == 200
        assert [r["id"] for r in response.data["results"]] == ids
        # every rule exactly once
        assert client.post(f"{env['project_url']}reorder/", {"ids": ids[:2]}, format="json").status_code == 400
        assert client.post(f"{env['project_url']}reorder/", {"ids": ids + [ids[0]]}, format="json").status_code == 400
        assert client.post(f"{env['project_url']}reorder/", {"ids": "x"}, format="json").status_code == 400

    def test_runs_pagination_and_filters(self, env):
        rule = make_rule(env["workspace"], env["project"], trigger="manual", name="Logger")
        other = make_rule(env["workspace"], env["project"], trigger="manual")
        for index in range(3):
            AutomationRun.objects.create(
                rule=rule,
                workspace=env["workspace"],
                issue=env["issue"],
                trigger_type="manual",
                status="success" if index else "error",
                actions=[{"type": "set_state", "status": "success", "message": "ok"}],
                error=None if index else "boom",
                depth=0,
                duration_ms=7,
                event={"summary": "Run manually", "url": None},
            )
        AutomationRun.objects.create(rule=other, workspace=env["workspace"], trigger_type="manual", status="no_match")
        client = _client(env["member"])
        page = client.get(f"{env['project_url']}{rule.id}/runs/?per_page=2")
        assert page.status_code == 200
        assert page.data["count"] == 2 and page.data["next_page_results"] is True
        assert {"results", "next_cursor", "prev_cursor", "next_page_results", "total_results"} <= set(page.data)
        run = page.data["results"][0]
        assert set(run) == {
            "id",
            "rule",
            "rule_name",
            "issue",
            "trigger_type",
            "status",
            "actions",
            "error",
            "depth",
            "duration_ms",
            "created_at",
            "event",
        }
        assert run["rule_name"] == "Logger"
        assert run["issue"] == {
            "id": str(env["issue"].id),
            "key": f"WEB-{env['issue'].sequence_id}",
            "name": env["issue"].name,
            "project_id": str(env["project"].id),
        }
        assert run["event"] == {"summary": "Run manually", "url": None}
        next_page = client.get(f"{env['project_url']}{rule.id}/runs/?per_page=2&cursor={page.data['next_cursor']}")
        assert next_page.data["count"] == 1

        all_runs = client.get(f"{env['project_url']}runs/")
        assert all_runs.data["total_results"] == 4
        errors = client.get(f"{env['project_url']}runs/?status=error")
        assert [r["error"] for r in errors.data["results"]] == ["boom"]
        assert client.get(f"{env['project_url']}runs/?status=nope").status_code == 400

    def test_webhook_secret_is_masked_for_readers_and_kept_on_save(self, env):
        client = _client(env["admin"])
        with patch("plane.utils.ip_address.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            created = client.post(
                env["project_url"],
                _payload(
                    env,
                    actions=[
                        {"type": "send_webhook", "config": {"url": "https://hooks.example.com/x", "secret": "s3"}}
                    ],
                ),
                format="json",
            )
            assert created.status_code == 201, created.data
            assert created.data["actions"][0]["config"]["secret"] == "s3"
            url = f"{env['project_url']}{created.data['id']}/"
            masked = _client(env["member"]).get(url).data["actions"][0]["config"]
            assert masked["secret"] == "********"
            # an editor saving the masked value keeps the secret
            response = client.patch(url, {"actions": [{"type": "send_webhook", "config": masked}]}, format="json")
            assert response.status_code == 200, response.data
        assert AutomationRule.objects.get(pk=created.data["id"]).actions[0]["config"]["secret"] == "s3"

    def test_scheduled_rule_gets_next_run_at(self, env):
        client = _client(env["admin"])
        response = client.post(
            env["project_url"],
            _payload(
                env,
                trigger={"type": "scheduled", "config": {"schedule": {"frequency": "daily", "time": "09:00"}}},
                conditions={"items": []},
            ),
            format="json",
        )
        assert response.status_code == 201, response.data
        assert response.data["next_run_at"] is not None
        url = f"{env['project_url']}{response.data['id']}/"
        assert client.patch(url, {"is_enabled": False}, format="json").data["next_run_at"] is None


class TestWorkspaceRules:
    def test_crud_and_project_ids(self, env):
        client = _client(env["admin"])
        other = make_project(env["workspace"], env["admin"], "OPS")
        response = client.post(
            env["workspace_url"],
            {
                "name": "Close everywhere",
                "project_ids": [str(env["project"].id), str(other.id)],
                "trigger": {"type": "github_pull_request_merged", "config": {}},
                "actions": [{"type": "set_state", "config": {"state_group": "completed"}}],
            },
            format="json",
        )
        assert response.status_code == 201, response.data
        rule = response.data
        assert rule["scope"] == "workspace" and rule["project"] is None
        assert set(rule["project_ids"]) == {str(env["project"].id), str(other.id)}
        assert [r["id"] for r in client.get(env["workspace_url"]).data["results"]] == [rule["id"]]
        # project rules are not listed here, nor workspace rules in the project list
        make_rule(env["workspace"], env["project"], trigger="manual")
        assert len(client.get(env["workspace_url"]).data["results"]) == 1
        assert all(r["scope"] == "project" for r in client.get(env["project_url"]).data["results"])

        foreign_owner = make_user(env["workspace"])
        foreign_ws = Workspace.objects.create(name="Foreign", slug="foreign-ws", owner=foreign_owner)
        foreign_project = make_project(foreign_ws, foreign_owner, "FOR")
        bad = client.patch(
            f"{env['workspace_url']}{rule['id']}/", {"project_ids": [str(foreign_project.id)]}, format="json"
        )
        assert bad.status_code == 400 and "project_ids" in bad.data
        # limiting the projects re-validates the ids the rule uses
        state_rule = client.post(
            env["workspace_url"],
            {
                "name": "Specific state",
                "trigger": {"type": "manual", "config": {}},
                "actions": [{"type": "set_state", "config": {"state_id": str(env["states"]["done"].id)}}],
            },
            format="json",
        )
        assert state_rule.status_code == 201
        moved = client.patch(
            f"{env['workspace_url']}{state_rule.data['id']}/", {"project_ids": [str(other.id)]}, format="json"
        )
        assert moved.status_code == 400 and "actions.0.config.state_id" in moved.data

    def test_permissions(self, env):
        rule = make_rule(env["workspace"], trigger="manual")
        detail = f"{env['workspace_url']}{rule.id}/"
        for user in ("member", "outsider", "project_admin", "admin"):
            assert _client(env[user]).get(env["workspace_url"]).status_code == 200, user
            assert _client(env[user]).get(f"{env['workspace_url']}runs/").status_code == 200, user
        assert _client(env["guest"]).get(env["workspace_url"]).status_code == 403
        # project admins are not workspace admins
        for user in ("member", "project_admin", "guest"):
            client = _client(env[user])
            assert (
                client.post(
                    env["workspace_url"], {"name": "x", "trigger": {"type": "manual"}}, format="json"
                ).status_code
                == 403
            )
            assert client.patch(detail, {"name": "x"}, format="json").status_code == 403
            assert client.delete(detail).status_code == 403
            assert client.post(f"{detail}duplicate/").status_code == 403
            assert (
                client.post(f"{env['workspace_url']}reorder/", {"ids": [str(rule.id)]}, format="json").status_code
                == 403
            )
        admin = _client(env["admin"])
        assert admin.post(f"{detail}duplicate/").status_code == 201
        assert admin.delete(detail).status_code == 204

    def test_runs_hide_items_of_projects_the_member_is_not_in(self, env):
        rule = make_rule(env["workspace"], trigger="manual")
        AutomationRun.objects.create(
            rule=rule, workspace=env["workspace"], issue=env["issue"], trigger_type="manual", status="success"
        )
        AutomationRun.objects.create(rule=rule, workspace=env["workspace"], trigger_type="scheduled", status="no_match")
        assert _client(env["admin"]).get(f"{env['workspace_url']}runs/").data["total_results"] == 2
        assert _client(env["member"]).get(f"{env['workspace_url']}{rule.id}/runs/").data["total_results"] == 2
        assert _client(env["outsider"]).get(f"{env['workspace_url']}runs/").data["total_results"] == 1

    def test_catalog(self, env):
        url = f"/api/workspaces/{env['workspace'].slug}/automations/catalog/"
        response = _client(env["member"]).get(url)
        assert response.status_code == 200
        assert set(response.data) == {"triggers", "conditions", "actions", "smart_values"}
        assert "work_item.key" in response.data["smart_values"]
        assert _client(env["guest"]).get(url).status_code == 403
        stranger = APIClient()
        assert stranger.get(url).status_code in (401, 403)


class TestManualRuns:
    def _urls(self, env, rule_id=None):
        project_url = f"/api/workspaces/{env['workspace'].slug}/projects/{env['project'].id}"
        base = f"{project_url}/issues/{env['issue'].id}/automations/manual/"
        return base, f"{base}{rule_id}/run/" if rule_id else None

    def test_list_and_run(self, env):
        project_rule = make_rule(env["workspace"], env["project"], trigger="manual", name="P", sort_order=1)
        workspace_rule = make_rule(env["workspace"], trigger="manual", name="W")
        other = make_project(env["workspace"], env["admin"], "OPS")
        make_rule(env["workspace"], trigger="manual", name="Elsewhere", project_ids=[str(other.id)])
        make_rule(env["workspace"], env["project"], trigger="manual", name="Off", is_enabled=False)
        make_rule(env["workspace"], env["project"], trigger="work_item_created", name="Not manual")
        list_url, run_url = self._urls(env, project_rule.id)

        response = _client(env["member"]).get(list_url)
        assert response.status_code == 200
        assert response.data["results"] == [
            {"id": str(project_rule.id), "name": "P", "scope": "project"},
            {"id": str(workspace_rule.id), "name": "W", "scope": "workspace"},
        ]

        with (
            patch.object(automation_dispatch, "delay") as delay,
            patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn()),
        ):
            response = _client(env["member"]).post(run_url)
        assert response.status_code == 202
        event = delay.call_args.args[0]
        assert event["run_id"] == response.data["run_id"]
        assert event["target_rule_id"] == str(project_rule.id)
        assert event["triggers"] == ["manual"]
        assert event["actor_id"] == str(env["member"].id)
        assert event["origin"] == "user" and event["depth"] == 0

        # the queued event runs the rule and the run gets the returned id
        from plane.utils.automation.engine import dispatch

        [run] = dispatch(event)
        assert str(run.id) == response.data["run_id"]

    def test_permissions(self, env):
        project_rule = make_rule(env["workspace"], env["project"], trigger="manual")
        not_manual = make_rule(env["workspace"], env["project"], trigger="work_item_created")
        disabled = make_rule(env["workspace"], env["project"], trigger="manual", is_enabled=False)
        list_url, run_url = self._urls(env, project_rule.id)
        for user in ("guest", "outsider"):
            assert _client(env[user]).get(list_url).status_code == 403
            assert _client(env[user]).post(run_url).status_code == 403
        member = _client(env["member"])
        assert member.post(self._urls(env, not_manual.id)[1]).status_code == 404
        assert member.post(self._urls(env, disabled.id)[1]).status_code == 404
        assert member.post(self._urls(env, uuid4())[1]).status_code == 404
        # an item of another project
        other = make_project(env["workspace"], env["admin"], "OPS")
        foreign_item = make_issue(other, make_states(other)["todo"])
        project_url = f"/api/workspaces/{env['workspace'].slug}/projects/{env['project'].id}"
        url = f"{project_url}/issues/{foreign_item.id}/automations/manual/"
        assert member.get(url).status_code == 404


@pytest.mark.unit
def test_migrations_lockfile_points_at_the_latest_db_migration():
    lockfile = Path(settings.BASE_DIR).parent / "migrations_lockfile.txt"
    leaves = parse(lockfile.read_text())
    migrations = sorted(
        path.stem for path in (Path(settings.BASE_DIR) / "db" / "migrations").glob("[0-9][0-9][0-9][0-9]_*.py")
    )
    assert leaves["db"] == migrations[-1]
    assert "0130_automations" in migrations
