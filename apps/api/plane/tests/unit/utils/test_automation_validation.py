# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Automation registry, catalog, rule validation and smart-value templating."""

from unittest.mock import patch

import pytest
from rest_framework import serializers

from plane.db.models import Cycle, Label, Module, User, Workspace
from plane.tests.automation_helpers import make_project, make_states
from plane.utils.automation import registry as R
from plane.utils.automation.actions import HANDLERS
from plane.utils.automation.templating import render, to_html
from plane.utils.automation.validation import (
    SECRET_MASK,
    Scope,
    validate_actions,
    validate_conditions,
    validate_schedule,
    validate_trigger,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def setup(db, workspace, create_user):
    project = make_project(workspace, create_user, "WEB")
    other = make_project(workspace, create_user, "OPS")
    states = make_states(project)
    other_states = make_states(other)
    # not a member of the test workspace
    foreign_owner = User.objects.create(email="foreign@plane.so", username="foreign-owner")
    foreign_ws = Workspace.objects.create(name="Foreign", slug="foreign-ws", owner=foreign_owner)
    foreign_project = make_project(foreign_ws, foreign_owner, "FOR")
    return {
        "project": project,
        "other": other,
        "states": states,
        "other_states": other_states,
        "label": Label.objects.create(name="bug", project=project, workspace=workspace),
        "other_label": Label.objects.create(name="ops", project=other, workspace=workspace),
        "cycle": Cycle.objects.create(name="C1", project=project, workspace=workspace, owned_by=create_user),
        "module": Module.objects.create(name="M1", project=project, workspace=workspace),
        "foreign_state": make_states(foreign_project)["done"],
        "user": create_user,
        "outsider": foreign_owner,
    }


def _project_scope(workspace, setup):
    return Scope(workspace, project=setup["project"])


def _raises(fn, *args, **kwargs):
    with pytest.raises(serializers.ValidationError) as info:
        fn(*args, **kwargs)
    return info.value.detail


class TestRegistry:
    def test_every_action_has_a_handler(self):
        assert set(HANDLERS) == set(R.ACTIONS)

    def test_catalog_shape(self):
        catalog = R.catalog()
        assert {t["type"] for t in catalog["triggers"]} == set(R.TRIGGERS)
        assert {a["type"] for a in catalog["actions"]} == set(R.ACTIONS)
        assert {c["field"] for c in catalog["conditions"]} == set(R.CONDITIONS)
        assert catalog["smart_values"] == list(R.SMART_VALUES)
        for trigger in catalog["triggers"]:
            assert trigger["group"] in ("work_item", "schedule", "manual", "github")
            for field in trigger["config_fields"]:
                assert field["kind"] in R.VALUE_KINDS
        for condition in catalog["conditions"]:
            for operator in condition["operators"]:
                assert operator["value"] in R.VALUE_KINDS
        for action in catalog["actions"]:
            for field in action["config_fields"]:
                assert set(field) <= {"key", "kind", "required", "options"}
                assert field["kind"] in R.VALUE_KINDS
        github = {t["type"] for t in catalog["triggers"] if t["group"] == "github"}
        assert github == {
            "github_branch_created",
            "github_commit_pushed",
            "github_pull_request_opened",
            "github_pull_request_draft",
            "github_pull_request_ready_for_review",
            "github_pull_request_merged",
            "github_pull_request_closed",
            "github_pull_request_reopened",
        }


@pytest.mark.django_db
class TestTriggerValidation:
    def test_unknown_type(self, workspace, setup):
        assert "trigger.type" in _raises(validate_trigger, {"type": "nope"}, _project_scope(workspace, setup))

    def test_work_item_updated_fields(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        assert validate_trigger(
            {"type": "work_item_updated", "config": {"fields": ["state", "labels", "state"]}}, scope
        )["config"] == {"fields": ["state", "labels"]}
        assert "trigger.config.fields" in _raises(
            validate_trigger, {"type": "work_item_updated", "config": {"fields": ["secret"]}}, scope
        )

    def test_state_changed_ids_must_be_in_project(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        ok = validate_trigger(
            {
                "type": "state_changed",
                "config": {"to_states": [str(setup["states"]["done"].id)], "from_groups": ["started"]},
            },
            scope,
        )
        assert ok["config"]["to_states"] == [str(setup["states"]["done"].id)]
        assert ok["config"]["from_states"] == [] and ok["config"]["to_groups"] == []
        # a state of another project of the workspace
        assert "trigger.config.to_states" in _raises(
            validate_trigger,
            {"type": "state_changed", "config": {"to_states": [str(setup["other_states"]["done"].id)]}},
            scope,
        )
        assert "trigger.config.from_groups" in _raises(
            validate_trigger, {"type": "state_changed", "config": {"from_groups": ["triage"]}}, scope
        )

    def test_workspace_scope_accepts_states_of_any_workspace_project_but_not_foreign(self, workspace, setup):
        scope = Scope(workspace)
        validate_trigger(
            {"type": "state_changed", "config": {"to_states": [str(setup["other_states"]["done"].id)]}}, scope
        )
        assert "trigger.config.to_states" in _raises(
            validate_trigger,
            {"type": "state_changed", "config": {"to_states": [str(setup["foreign_state"].id)]}},
            scope,
        )
        # limited to some projects: only their states
        limited = Scope(workspace, project_ids=[str(setup["project"].id)])
        assert "trigger.config.to_states" in _raises(
            validate_trigger,
            {"type": "state_changed", "config": {"to_states": [str(setup["other_states"]["done"].id)]}},
            limited,
        )

    def test_due_date_and_github(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        assert validate_trigger({"type": "due_date_approaching", "config": {}}, scope)["config"] == {"days_before": 1}
        assert "trigger.config.days_before" in _raises(
            validate_trigger, {"type": "due_date_approaching", "config": {"days_before": -1}}, scope
        )
        assert validate_trigger(
            {"type": "github_pull_request_merged", "config": {"repositories": ["acme/web", "ACME/web"]}}, scope
        )["config"] == {"repositories": ["acme/web"]}
        assert "trigger.config.repositories" in _raises(
            validate_trigger, {"type": "github_branch_created", "config": {"repositories": ["not a repo"]}}, scope
        )

    @pytest.mark.parametrize(
        "schedule,error",
        [
            ({"frequency": "daily", "time": "09:30", "weekdays": []}, None),
            ({"frequency": "hourly", "time": "00:15"}, None),
            ({"frequency": "weekly", "time": "09:00", "weekdays": [1, 5, 1]}, None),
            ({"frequency": "weekly", "time": "09:00", "weekdays": []}, "weekdays"),
            ({"frequency": "monthly", "time": "09:00"}, "frequency"),
            ({"frequency": "daily", "time": "24:00"}, "time"),
            ({"frequency": "daily", "time": "9:00"}, "time"),
            ({"frequency": "daily", "time": "09:00", "weekdays": [7]}, "weekdays"),
            ({"frequency": "daily", "time": "09:00", "weekdays": [True]}, "weekdays"),
        ],
    )
    def test_schedule(self, schedule, error):
        if error is None:
            result = validate_schedule(schedule)
            assert result["weekdays"] == sorted(set(schedule.get("weekdays") or []))
        else:
            detail = _raises(validate_schedule, schedule)
            assert any(error in key for key in detail)


@pytest.mark.django_db
class TestConditionValidation:
    def test_unknown_field_and_operator(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        assert "conditions.items.0.field" in _raises(
            validate_conditions, {"items": [{"field": "secret", "operator": "in"}]}, scope, "manual"
        )
        assert "conditions.items.0.operator" in _raises(
            validate_conditions, {"items": [{"field": "state", "operator": "contains"}]}, scope, "manual"
        )
        assert "conditions.match" in _raises(validate_conditions, {"match": "most", "items": []}, scope, "manual")

    def test_values(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        result = validate_conditions(
            {
                "match": "any",
                "items": [
                    {"field": "state", "operator": "in", "value": [str(setup["states"]["todo"].id)]},
                    {"field": "labels", "operator": "is_empty", "value": "ignored"},
                    {"field": "target_date", "operator": "within_next_days", "value": 3},
                    {"field": "title", "operator": "contains", "value": "  login "},
                    {"field": "priority", "operator": "not_in", "value": ["urgent"]},
                    {"field": "actor", "operator": "in", "value": [str(setup["user"].id)]},
                ],
            },
            scope,
            "work_item_updated",
        )
        assert result["match"] == "any"
        assert result["items"][1]["value"] is None
        assert result["items"][2]["value"] == 3
        assert result["items"][3]["value"] == "login"

    def test_cross_project_and_foreign_ids_rejected(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        for field, operator, value in [
            ("state", "in", [str(setup["other_states"]["todo"].id)]),
            ("labels", "contains_any", [str(setup["other_label"].id)]),
            ("assignees", "contains_any", [str(setup["outsider"].id)]),
            ("created_by", "in", ["00000000-0000-0000-0000-000000000000"]),
            ("cycle", "in", ["not-a-uuid"]),
        ]:
            detail = _raises(
                validate_conditions,
                {"items": [{"field": field, "operator": operator, "value": value}]},
                scope,
                "manual",
            )
            assert "conditions.items.0.value" in detail

    def test_github_conditions_only_for_github_triggers(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        repo = {"field": "github_repository", "operator": "in", "value": ["acme/web"]}
        branch = {"field": "github_base_branch", "operator": "equals", "value": "main"}
        validate_conditions({"items": [repo, branch]}, scope, "github_pull_request_merged")
        validate_conditions({"items": [repo]}, scope, "github_commit_pushed")
        assert "conditions.items.0.field" in _raises(
            validate_conditions, {"items": [branch]}, scope, "github_commit_pushed"
        )
        assert "conditions.items.0.field" in _raises(validate_conditions, {"items": [repo]}, scope, "work_item_created")

    def test_limits(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        items = [{"field": "parent", "operator": "is_empty"}] * (R.MAX_CONDITIONS + 1)
        assert "conditions.items" in _raises(validate_conditions, {"items": items}, scope, "manual")
        assert "conditions.items.0.value" in _raises(
            validate_conditions,
            {"items": [{"field": "title", "operator": "contains", "value": "x" * 300}]},
            scope,
            "manual",
        )


@pytest.mark.django_db
class TestActionValidation:
    def test_unknown_type(self, workspace, setup):
        assert "actions.0.type" in _raises(validate_actions, [{"type": "rm_rf"}], _project_scope(workspace, setup))

    def test_set_state(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        done = str(setup["states"]["done"].id)
        assert validate_actions([{"type": "set_state", "config": {"state_id": done}}], scope)[0]["config"] == {
            "state_id": done
        }
        # project rules need a state of the project, not a group
        assert "actions.0.config.state_group" in _raises(
            validate_actions, [{"type": "set_state", "config": {"state_group": "completed"}}], scope
        )
        assert "actions.0.config.state_id" in _raises(
            validate_actions,
            [{"type": "set_state", "config": {"state_id": str(setup["other_states"]["done"].id)}}],
            scope,
        )
        # workspace rules may use a group
        assert validate_actions([{"type": "set_state", "config": {"state_group": "completed"}}], Scope(workspace))[0][
            "config"
        ] == {"state_group": "completed"}

    def test_ids_and_configs(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        user = str(setup["user"].id)
        actions = validate_actions(
            [
                {"type": "assign", "config": {"mode": "set", "user_ids": [user], "include": ["creator"]}},
                {"type": "unassign", "config": {"all": True}},
                {"type": "add_labels", "config": {"label_ids": [str(setup["label"].id)]}},
                {"type": "set_date", "config": {"field": "target_date", "mode": "relative", "days": 3}},
                {"type": "set_date", "config": {"field": "start_date", "mode": "absolute", "date": "2027-01-31"}},
                {"type": "add_to_cycle", "config": {"cycle_id": "active"}},
                {"type": "add_to_cycle", "config": {"cycle_id": str(setup["cycle"].id)}},
                {"type": "add_to_module", "config": {"module_ids": [str(setup["module"].id)]}},
                {"type": "add_comment", "config": {"body": "Hi {{actor.name}}"}},
                {"type": "create_sub_work_item", "config": {"title": "QA {{work_item.key}}", "priority": "high"}},
                {"type": "notify", "config": {"recipients": ["assignees"], "message": "Look"}},
                {"type": "set_priority", "config": {"priority": "urgent"}},
            ],
            scope,
        )
        assert actions[3]["config"] == {"field": "target_date", "mode": "relative", "days": 3}
        assert actions[5]["config"] == {"cycle_id": "active"}
        assert actions[9]["config"]["assignee_ids"] == []

        bad = [
            ({"type": "assign", "config": {"mode": "add"}}, "actions.0.config.user_ids"),
            ({"type": "assign", "config": {"mode": "swap", "user_ids": [user]}}, "actions.0.config.mode"),
            ({"type": "assign", "config": {"user_ids": [str(setup["outsider"].id)]}}, "actions.0.config.user_ids"),
            (
                {"type": "add_labels", "config": {"label_ids": [str(setup["other_label"].id)]}},
                "actions.0.config.label_ids",
            ),
            ({"type": "add_labels", "config": {"label_ids": []}}, "actions.0.config.label_ids"),
            ({"type": "set_date", "config": {"field": "due", "mode": "clear"}}, "actions.0.config.field"),
            (
                {"type": "set_date", "config": {"field": "start_date", "mode": "absolute", "date": "31/01"}},
                "actions.0.config.date",
            ),
            ({"type": "add_to_cycle", "config": {"cycle_id": "latest"}}, "actions.0.config.cycle_id"),
            (
                {"type": "add_comment", "config": {"body": "x" * (R.MAX_COMMENT_TEMPLATE_LENGTH + 1)}},
                "actions.0.config.body",
            ),
            ({"type": "add_comment", "config": {"body": "   "}}, "actions.0.config.body"),
            ({"type": "create_sub_work_item", "config": {"title": "x" * 300}}, "actions.0.config.title"),
            ({"type": "notify", "config": {"message": "hi"}}, "actions.0.config.recipients"),
            ({"type": "set_priority", "config": {"priority": "p0"}}, "actions.0.config.priority"),
        ]
        for action, path in bad:
            assert path in _raises(validate_actions, [action], scope), action

        assert "actions" in _raises(
            validate_actions, [{"type": "set_priority", "config": {"priority": "low"}}] * 21, scope
        )

    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1/hook",
            "http://localhost/hook",
            "http://10.0.0.5/hook",
            "http://169.254.169.254/latest/meta-data",
            "http://[::1]/hook",
            "file:///etc/passwd",
            "ftp://example.com/hook",
        ],
    )
    def test_webhook_url_ssrf_rejected(self, workspace, setup, url):
        detail = _raises(
            validate_actions, [{"type": "send_webhook", "config": {"url": url}}], _project_scope(workspace, setup)
        )
        assert "actions.0.config.url" in detail

    def test_webhook_url_public_and_loopback_domain(self, workspace, setup, settings):
        scope = _project_scope(workspace, setup)
        settings.WEBHOOK_DISALLOWED_DOMAINS = ["plane.example"]
        with patch("plane.utils.ip_address.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            ok = validate_actions(
                [{"type": "send_webhook", "config": {"url": "https://hooks.example.com/x", "secret": "s3"}}], scope
            )
            assert ok[0]["config"] == {"url": "https://hooks.example.com/x", "secret": "s3", "include_work_item": True}
            assert "actions.0.config.url" in _raises(
                validate_actions, [{"type": "send_webhook", "config": {"url": "https://api.plane.example/x"}}], scope
            )
            # the host serving the request (the instance itself) is refused too
            assert "actions.0.config.url" in _raises(
                validate_actions,
                [{"type": "send_webhook", "config": {"url": "https://my.plane.host/x"}}],
                scope,
                request_host="plane.host:443",
            )

    def test_webhook_secret_mask_keeps_the_stored_secret(self, workspace, setup):
        scope = _project_scope(workspace, setup)
        previous = [{"type": "send_webhook", "config": {"url": "https://hooks.example.com/x", "secret": "s3"}}]
        with patch("plane.utils.ip_address.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            kept = validate_actions(
                [{"type": "send_webhook", "config": {"url": "https://hooks.example.com/x", "secret": SECRET_MASK}}],
                scope,
                previous_actions=previous,
            )
            assert kept[0]["config"]["secret"] == "s3"
            # a mask sent for another URL does not leak the secret to it
            moved = validate_actions(
                [{"type": "send_webhook", "config": {"url": "https://other.example.com/x", "secret": SECRET_MASK}}],
                scope,
                previous_actions=previous,
            )
            assert moved[0]["config"]["secret"] == ""


class TestTemplating:
    def test_render(self):
        values = {"work_item.key": "WEB-1", "actor.name": "<b>Ann</b>", "today": "2026-12-09"}
        assert (
            render("{{work_item.key}} by {{ actor.name }} on {{today}}", values) == "WEB-1 by <b>Ann</b> on 2026-12-09"
        )
        # unknown placeholders stay; nothing is evaluated
        assert (
            render("{{unknown.key}} {{__import__('os')}} {% if %}", values)
            == "{{unknown.key}} {{__import__('os')}} {% if %}"
        )
        assert render("", values) == ""

    def test_to_html_escapes(self):
        assert to_html("<script>x</script>\n\nok") == "<p>&lt;script&gt;x&lt;/script&gt;</p><p></p><p>ok</p>"
