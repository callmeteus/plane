# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The automation engine: conditions, every action, rule order, loop protection, run log, actors, GitHub.

Most tests run the whole pipeline synchronously (``sync_pipeline``): an action's change goes through
``issue_activity`` for real, which emits the follow-up automation events, which run the engine again.
"""

import hashlib
import hmac
import json
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from plane.db.models import (
    AutomationRun,
    Cycle,
    CycleIssue,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueComment,
    IssueDevelopmentLink,
    IssueLabel,
    IssueSubscriber,
    Label,
    Module,
    ModuleIssue,
    Notification,
    ProjectMember,
    User,
    WorkspaceGitHubInstallation,
    WorkspaceMember,
)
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
    sync_pipeline,
)
from plane.utils.automation import conditions as C
from plane.utils.automation.actors import OWNER_FALLBACK_NOTE, get_automation_bot
from plane.utils.automation.engine import dispatch, rules_for
from plane.utils.automation.items import display_name, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture
def env(workspace, create_user):
    project = make_project(workspace, create_user, "WEB")
    states = make_states(project)
    issue = make_issue(project, states["todo"])
    return {"workspace": workspace, "project": project, "states": states, "issue": issue, "user": create_user}


@pytest.fixture
def pipeline():
    with sync_pipeline() as mocks:
        yield mocks


def _event(env, triggers, issue=None, **extra):
    issue = issue or env["issue"]
    return {
        "workspace_id": str(env["workspace"].id),
        "project_id": str(issue.project_id),
        "issue_id": str(issue.id),
        "triggers": triggers,
        "changes": extra.pop("changes", {}),
        "actor_id": str(extra.pop("actor", env["user"]).id),
        "origin": extra.pop("origin", "user"),
        "depth": extra.pop("depth", 0),
        "rule_id": None,
        "github": extra.pop("github", None),
        "url": extra.pop("url", None),
        "summary": "test",
        **extra,
    }


def _manual(env, actions, conditions=None, issue=None, **rule_extra):
    rule = make_rule(
        env["workspace"], env["project"], trigger="manual", actions=actions, conditions=conditions, **rule_extra
    )
    [run] = dispatch(_event(env, ["manual"], issue=issue, target_rule_id=str(rule.id)))
    return rule, run


def _reload(issue):
    return Issue.objects.get(pk=issue.pk)


def _update_state(env, state, actor=None):
    """Change the item's state the way the app does (activity task included)."""
    from plane.bgtasks.issue_activities_task import issue_activity

    issue = _reload(env["issue"])
    old = str(issue.state_id)
    issue.state = state
    issue.save()
    issue_activity.delay(
        type="issue.activity.updated",
        requested_data=json.dumps({"state_id": str(state.id)}),
        current_instance=json.dumps({"state_id": old}),
        issue_id=str(issue.id),
        actor_id=str((actor or env["user"]).id),
        project_id=str(issue.project_id),
        epoch=int(timezone.now().timestamp()),
        notification=False,
    )


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------


class TestConditions:
    def _ctx(self, env, event=None, today=None, issue=None):
        issue = _reload(issue or env["issue"])
        return C.ConditionContext(snapshot(issue), issue.state.group, event or {}, today or date(2026, 12, 9))

    def _check(self, env, condition, event=None, today=None):
        """Python evaluation, and the queryset filter must agree on the same item."""
        ctx = self._ctx(env, event, today)
        result = C.evaluate(condition, ctx)
        q = C.condition_q(condition, ctx.today)
        if q is not None:
            assert Issue.issue_objects.filter(pk=env["issue"].pk).filter(q).exists() == result, condition
        return result

    def test_state_priority_title(self, env):
        todo, done = str(env["states"]["todo"].id), str(env["states"]["done"].id)
        assert self._check(env, {"field": "state", "operator": "in", "value": [todo]})
        assert not self._check(env, {"field": "state", "operator": "not_in", "value": [todo]})
        assert self._check(env, {"field": "state", "operator": "not_in", "value": [done]})
        assert self._check(env, {"field": "state_group", "operator": "in", "value": ["unstarted"]})
        assert self._check(env, {"field": "priority", "operator": "in", "value": ["none"]})
        assert self._check(env, {"field": "title", "operator": "contains", "value": "LOGIN"})
        assert self._check(env, {"field": "title", "operator": "not_contains", "value": "signup"})
        assert self._check(env, {"field": "created_by", "operator": "in", "value": [str(env["user"].id)]}) is (
            env["issue"].created_by_id == env["user"].id
        )

    def test_assignees_and_labels(self, env):
        other = make_user(env["workspace"])
        add_member(env["project"], other)
        assert self._check(env, {"field": "assignees", "operator": "is_empty"})
        IssueAssignee.objects.create(issue=env["issue"], assignee=other, project=env["project"])
        assert self._check(env, {"field": "assignees", "operator": "is_not_empty"})
        assert self._check(env, {"field": "assignees", "operator": "contains_any", "value": [str(other.id)]})
        assert not self._check(env, {"field": "assignees", "operator": "contains_none", "value": [str(other.id)]})

        bug = Label.objects.create(name="bug", project=env["project"], workspace=env["workspace"])
        ui = Label.objects.create(name="ui", project=env["project"], workspace=env["workspace"])
        IssueLabel.objects.create(issue=env["issue"], label=bug, project=env["project"])
        assert self._check(env, {"field": "labels", "operator": "contains_any", "value": [str(bug.id), str(ui.id)]})
        assert not self._check(env, {"field": "labels", "operator": "contains_all", "value": [str(bug.id), str(ui.id)]})
        IssueLabel.objects.create(issue=env["issue"], label=ui, project=env["project"])
        assert self._check(env, {"field": "labels", "operator": "contains_all", "value": [str(bug.id), str(ui.id)]})
        assert self._check(env, {"field": "labels", "operator": "contains_none", "value": [str(env["issue"].id)]})

    def test_cycle_module_parent(self, env):
        assert self._check(env, {"field": "cycle", "operator": "is_empty"})
        assert self._check(env, {"field": "module", "operator": "is_empty"})
        assert self._check(env, {"field": "parent", "operator": "is_empty"})
        cycle = Cycle.objects.create(name="C", project=env["project"], workspace=env["workspace"], owned_by=env["user"])
        CycleIssue.objects.create(cycle=cycle, issue=env["issue"], project=env["project"])
        module = Module.objects.create(name="M", project=env["project"], workspace=env["workspace"])
        ModuleIssue.objects.create(module=module, issue=env["issue"], project=env["project"])
        parent = make_issue(env["project"], env["states"]["todo"], name="Epic")
        Issue.objects.filter(pk=env["issue"].pk).update(parent=parent)
        assert self._check(env, {"field": "cycle", "operator": "in", "value": [str(cycle.id)]})
        assert self._check(env, {"field": "module", "operator": "in", "value": [str(module.id)]})
        assert self._check(env, {"field": "parent", "operator": "is_not_empty"})

    @pytest.mark.parametrize(
        "target,operator,value,expected",
        [
            (None, "is_empty", None, True),
            (date(2026, 12, 8), "is_not_empty", None, True),
            (date(2026, 12, 8), "overdue", None, True),
            (date(2026, 12, 9), "overdue", None, False),
            (date(2026, 12, 8), "before_today", None, True),
            (date(2026, 12, 10), "after_today", None, True),
            (date(2026, 12, 9), "after_today", None, False),
            (date(2026, 12, 12), "within_next_days", 3, True),
            (date(2026, 12, 13), "within_next_days", 3, False),
            (date(2026, 12, 9), "within_next_days", 0, True),
            (None, "within_next_days", 3, False),
        ],
    )
    def test_dates(self, env, target, operator, value, expected):
        Issue.objects.filter(pk=env["issue"].pk).update(target_date=target)
        assert self._check(env, {"field": "target_date", "operator": operator, "value": value}) is expected

    def test_overdue_ignores_closed_items(self, env):
        Issue.objects.filter(pk=env["issue"].pk).update(target_date=date(2026, 1, 1), state=env["states"]["done"])
        assert not self._check(env, {"field": "target_date", "operator": "overdue"})

    def test_actor_and_github(self, env):
        user_event = {"origin": "user", "actor_id": str(env["user"].id)}
        assert C.evaluate({"field": "actor", "operator": "is_not_automation"}, self._ctx(env, user_event))
        assert C.evaluate(
            {"field": "actor", "operator": "in", "value": [str(env["user"].id)]}, self._ctx(env, user_event)
        )
        automation_event = {"origin": "automation", "actor_id": str(env["user"].id)}
        assert C.evaluate({"field": "actor", "operator": "is_automation"}, self._ctx(env, automation_event))
        assert not C.evaluate(
            {"field": "actor", "operator": "in", "value": [str(env["user"].id)]}, self._ctx(env, automation_event)
        )
        github = {"github": {"repository": "Acme/Web", "base_branch": "main"}}
        assert C.evaluate(
            {"field": "github_repository", "operator": "in", "value": ["acme/web"]}, self._ctx(env, github)
        )
        assert C.evaluate(
            {"field": "github_base_branch", "operator": "equals", "value": "main"}, self._ctx(env, github)
        )
        assert not C.evaluate(
            {"field": "github_base_branch", "operator": "equals", "value": "dev"}, self._ctx(env, github)
        )

    def test_match_all_any(self, env):
        yes = {"field": "priority", "operator": "in", "value": ["none"]}
        no = {"field": "priority", "operator": "in", "value": ["urgent"]}
        ctx = self._ctx(env)
        assert C.matches({"match": "all", "items": []}, ctx)
        assert not C.matches({"match": "all", "items": [yes, no]}, ctx)
        assert C.matches({"match": "any", "items": [yes, no]}, ctx)
        # event-only conditions: "all" pre-filters the rest, "any" can't pre-filter
        actor = {"field": "actor", "operator": "is_automation"}
        assert Issue.issue_objects.filter(C.to_q({"match": "all", "items": [no, actor]}, ctx.today)).count() == 0
        assert Issue.issue_objects.filter(C.to_q({"match": "any", "items": [no, actor]}, ctx.today)).count() == 1


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


class TestActions:
    def test_set_state_goes_through_the_app_path(self, env, pipeline):
        done = env["states"]["done"]
        rule, run = _manual(env, [{"type": "set_state", "config": {"state_id": str(done.id)}}], name="Close it")
        issue = _reload(env["issue"])
        assert issue.state_id == done.id
        assert issue.completed_at is not None
        bot = get_automation_bot(env["workspace"].id)
        assert issue.updated_by_id == bot.id
        assert run.status == "success"
        assert run.actions == [{"type": "set_state", "status": "success", "message": "State set to Done."}]
        [activity] = IssueActivity.objects.filter(issue=issue, field="state")
        assert activity.actor_id == bot.id
        assert activity.new_identifier == done.id
        assert activity.automation == {"rule_id": str(rule.id), "rule_name": "Close it", "url": None}
        # notifications and outgoing webhooks are queued like for a user change
        assert pipeline["notifications"].called
        assert pipeline["model_activity"].call_args.kwargs["requested_data"] == {"state_id": str(done.id)}

    def test_set_state_already_there_is_skipped(self, env, pipeline):
        _, run = _manual(env, [{"type": "set_state", "config": {"state_id": str(env["states"]["todo"].id)}}])
        assert run.status == "success"
        assert run.actions[0]["status"] == "skipped"
        assert not IssueActivity.objects.filter(issue=env["issue"], field="state").exists()

    def test_workspace_rule_state_group_and_foreign_state(self, env, pipeline):
        other = make_project(env["workspace"], env["user"], "OPS")
        other_states = make_states(other)
        rule = make_rule(
            env["workspace"],
            trigger="manual",
            actions=[
                {"type": "set_state", "config": {"state_id": str(other_states["done"].id)}},
                {"type": "set_state", "config": {"state_group": "started"}},
            ],
        )
        [run] = dispatch(_event(env, ["manual"], target_rule_id=str(rule.id)))
        assert [a["status"] for a in run.actions] == ["skipped", "success"]
        assert "does not belong" in run.actions[0]["message"]
        # first state of the group, by sequence
        assert _reload(env["issue"]).state_id == env["states"]["progress"].id

    def test_priority_assign_unassign(self, env, pipeline):
        ann = make_user(env["workspace"], display_name="ann")
        add_member(env["project"], ann)
        guest = make_user(env["workspace"])
        add_member(env["project"], guest, role=GUEST)
        _, run = _manual(
            env,
            [
                {"type": "set_priority", "config": {"priority": "urgent"}},
                {"type": "assign", "config": {"mode": "add", "user_ids": [str(ann.id), str(guest.id)]}},
                {"type": "assign", "config": {"mode": "add", "user_ids": [], "include": ["actor"]}},
            ],
        )
        issue = _reload(env["issue"])
        assert issue.priority == "urgent"
        assert set(snapshot(issue)["assignee_ids"]) == {str(ann.id), str(env["user"].id)}
        assert run.status == "success"
        assert "1 user(s) can't be assigned here" in run.actions[1]["message"]
        assert IssueActivity.objects.filter(issue=issue, field="assignees").count() == 2

        _, run = _manual(env, [{"type": "unassign", "config": {"user_ids": [str(ann.id)]}}])
        assert snapshot(_reload(env["issue"]))["assignee_ids"] == [str(env["user"].id)]
        _, run = _manual(env, [{"type": "assign", "config": {"mode": "set", "user_ids": [str(ann.id)]}}])
        assert snapshot(_reload(env["issue"]))["assignee_ids"] == [str(ann.id)]
        _, run = _manual(env, [{"type": "unassign", "config": {"all": True}}])
        assert snapshot(_reload(env["issue"]))["assignee_ids"] == []

    def test_labels(self, env, pipeline):
        bug = Label.objects.create(name="bug", project=env["project"], workspace=env["workspace"])
        other = make_project(env["workspace"], env["user"], "OPS")
        foreign = Label.objects.create(name="ops", project=other, workspace=env["workspace"])
        _, run = _manual(env, [{"type": "add_labels", "config": {"label_ids": [str(bug.id), str(foreign.id)]}}])
        assert snapshot(_reload(env["issue"]))["label_ids"] == [str(bug.id)]
        _, run = _manual(env, [{"type": "add_labels", "config": {"label_ids": [str(foreign.id)]}}])
        assert run.actions[0]["status"] == "skipped"
        _, run = _manual(env, [{"type": "remove_labels", "config": {"label_ids": [str(bug.id)]}}])
        assert snapshot(_reload(env["issue"]))["label_ids"] == []
        assert run.status == "success"

    def test_dates(self, env, pipeline):
        with patch("plane.utils.automation.engine.local_today", return_value=date(2026, 12, 9)):
            _manual(env, [{"type": "set_date", "config": {"field": "target_date", "mode": "relative", "days": 3}}])
            assert _reload(env["issue"]).target_date == date(2026, 12, 12)
            _manual(
                env, [{"type": "set_date", "config": {"field": "start_date", "mode": "absolute", "date": "2026-12-10"}}]
            )
            assert _reload(env["issue"]).start_date == date(2026, 12, 10)
            # start after due: error, nothing changes
            _, run = _manual(
                env, [{"type": "set_date", "config": {"field": "start_date", "mode": "absolute", "date": "2027-01-01"}}]
            )
            assert run.status == "error"
            assert "can't be after" in run.error
            assert _reload(env["issue"]).start_date == date(2026, 12, 10)
            _manual(env, [{"type": "set_date", "config": {"field": "target_date", "mode": "clear"}}])
            assert _reload(env["issue"]).target_date is None

    def test_cycles(self, env, pipeline):
        now = timezone.now()
        active = Cycle.objects.create(
            name="Now",
            project=env["project"],
            workspace=env["workspace"],
            owned_by=env["user"],
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=6),
        )
        later = Cycle.objects.create(
            name="Later",
            project=env["project"],
            workspace=env["workspace"],
            owned_by=env["user"],
            start_date=now + timedelta(days=7),
            end_date=now + timedelta(days=14),
        )
        old = Cycle.objects.create(
            name="Old",
            project=env["project"],
            workspace=env["workspace"],
            owned_by=env["user"],
            start_date=now - timedelta(days=14),
            end_date=now - timedelta(days=7),
        )
        _, run = _manual(env, [{"type": "add_to_cycle", "config": {"cycle_id": "active"}}])
        assert CycleIssue.objects.get(issue=env["issue"]).cycle_id == active.id
        assert IssueActivity.objects.filter(issue=env["issue"], field="cycles", verb="created").exists()
        _, run = _manual(env, [{"type": "add_to_cycle", "config": {"cycle_id": str(later.id)}}])
        assert CycleIssue.objects.get(issue=env["issue"]).cycle_id == later.id
        assert IssueActivity.objects.filter(issue=env["issue"], field="cycles", verb="updated").exists()
        _, run = _manual(env, [{"type": "add_to_cycle", "config": {"cycle_id": str(old.id)}}])
        assert run.actions[0]["status"] == "skipped"
        assert "completed" in run.actions[0]["message"]

    def test_modules(self, env, pipeline):
        m1 = Module.objects.create(name="M1", project=env["project"], workspace=env["workspace"])
        m2 = Module.objects.create(name="M2", project=env["project"], workspace=env["workspace"])
        _manual(env, [{"type": "add_to_module", "config": {"module_ids": [str(m1.id)]}}])
        _, run = _manual(env, [{"type": "add_to_module", "config": {"module_ids": [str(m1.id), str(m2.id)]}}])
        assert set(ModuleIssue.objects.filter(issue=env["issue"]).values_list("module_id", flat=True)) == {m1.id, m2.id}
        assert run.actions[0]["message"] == "Added to M2."
        assert IssueActivity.objects.filter(issue=env["issue"], field="modules").count() == 2

    def test_comment_with_smart_values(self, env, pipeline, settings):
        settings.WEB_URL = "https://plane.example"
        rule, run = _manual(
            env,
            [
                {
                    "type": "add_comment",
                    "config": {
                        "body": "{{work_item.key}} <b>{{rule.name}}</b> by {{actor.name}}\n{{work_item.url}} {{nope}}"
                    },
                }
            ],
            name="Greeter",
        )
        comment = IssueComment.objects.get(issue=env["issue"])
        bot = get_automation_bot(env["workspace"].id)
        assert comment.actor_id == bot.id
        name = display_name(env["user"])
        assert comment.comment_html == (
            f"<p>WEB-{env['issue'].sequence_id} &lt;b&gt;Greeter&lt;/b&gt; by {name}</p>"
            f"<p>https://plane.example/{env['workspace'].slug}/browse/WEB-{env['issue'].sequence_id}/ {{{{nope}}}}</p>"
        )
        activity = IssueActivity.objects.get(issue=env["issue"], field="comment")
        assert activity.automation["rule_id"] == str(rule.id)

    def test_create_sub_work_item_and_parent_state(self, env, pipeline):
        ann = make_user(env["workspace"])
        add_member(env["project"], ann)
        _, run = _manual(
            env,
            [
                {
                    "type": "create_sub_work_item",
                    "config": {
                        "title": "QA for {{work_item.key}}",
                        "state_id": str(env["states"]["progress"].id),
                        "priority": "high",
                        "assignee_ids": [str(ann.id)],
                    },
                }
            ],
        )
        child = Issue.issue_objects.get(parent=env["issue"])
        assert child.name == f"QA for WEB-{env['issue'].sequence_id}"
        assert child.state_id == env["states"]["progress"].id
        assert child.priority == "high"
        assert child.created_by_id == get_automation_bot(env["workspace"].id).id
        assert snapshot(child)["assignee_ids"] == [str(ann.id)]
        assert run.actions[0]["message"] == f"Created WEB-{child.sequence_id}."
        assert IssueActivity.objects.get(issue=child, verb="created", field__isnull=True).automation is not None

        _, run = _manual(
            env, [{"type": "set_parent_state", "config": {"state_id": str(env["states"]["review"].id)}}], issue=child
        )
        assert _reload(env["issue"]).state_id == env["states"]["review"].id
        _, run = _manual(env, [{"type": "set_parent_state", "config": {"state_id": str(env["states"]["done"].id)}}])
        assert run.actions[0]["status"] == "skipped"

    def test_notify(self, env, pipeline):
        ann = make_user(env["workspace"])
        add_member(env["project"], ann)
        outsider = make_user(env["workspace"])  # not a project member
        IssueAssignee.objects.create(issue=env["issue"], assignee=ann, project=env["project"])
        IssueSubscriber.objects.create(issue=env["issue"], subscriber=env["user"], project=env["project"])
        _, run = _manual(
            env,
            [
                {
                    "type": "notify",
                    "config": {
                        "recipients": ["assignees", "subscribers"],
                        "user_ids": [str(outsider.id)],
                        "message": "Look at {{work_item.key}}",
                    },
                }
            ],
        )
        notifications = Notification.objects.filter(entity_identifier=env["issue"].id, sender="in_app:automation")
        assert {n.receiver_id for n in notifications} == {ann.id, env["user"].id}
        notification = notifications.first()
        assert notification.title == f"Look at WEB-{env['issue'].sequence_id}"
        assert notification.data["issue_activity"]["field"] == "automation"
        assert notification.triggered_by_id == get_automation_bot(env["workspace"].id).id
        assert run.actions[0]["message"] == "Notified 2 user(s)."

    def test_send_webhook(self, env, pipeline):
        response = MagicMock(status_code=202)
        with patch("plane.utils.automation.actions.pinned_fetch", return_value=response) as fetch:
            rule, run = _manual(
                env,
                [
                    {
                        "type": "send_webhook",
                        "config": {"url": "https://hooks.example.com/x", "secret": "s3cret", "include_work_item": True},
                    }
                ],
            )
        assert run.status == "success"
        assert run.actions[0]["message"] == "HTTP 202"
        args, kwargs = fetch.call_args
        assert args == ("POST", "https://hooks.example.com/x")
        assert kwargs["timeout"] == 10
        body = kwargs["data"]
        expected = hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
        assert kwargs["headers"]["X-Plane-Automation-Signature"] == expected
        payload = json.loads(body)
        assert payload["rule"]["id"] == str(rule.id)
        assert payload["event"]["trigger"] == "manual"
        assert payload["work_item"]["key"] == f"WEB-{env['issue'].sequence_id}"
        assert "description_html" not in payload["work_item"]

    def test_send_webhook_failures(self, env, pipeline):
        with patch("plane.utils.automation.actions.pinned_fetch", return_value=MagicMock(status_code=500)):
            _, run = _manual(env, [{"type": "send_webhook", "config": {"url": "https://hooks.example.com/x"}}])
        assert run.status == "error" and "HTTP 500" in run.error
        # the SSRF guard runs again when sending (DNS may have changed since the rule was saved)
        with patch("plane.utils.ip_address.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.1", 443))]):
            _, run = _manual(env, [{"type": "send_webhook", "config": {"url": "https://hooks.example.com/x"}}])
        assert run.status == "error" and "not allowed" in run.error

    def test_one_failing_action_makes_the_run_partial(self, env, pipeline):
        with patch("plane.utils.automation.actions.pinned_fetch", return_value=MagicMock(status_code=500)):
            _, run = _manual(
                env,
                [
                    {"type": "send_webhook", "config": {"url": "https://hooks.example.com/x"}},
                    {"type": "set_priority", "config": {"priority": "high"}},
                ],
            )
        assert run.status == "partial"
        assert [a["status"] for a in run.actions] == ["error", "success"]
        assert _reload(env["issue"]).priority == "high"


# ---------------------------------------------------------------------------
# Rule selection, order, loop protection, run log
# ---------------------------------------------------------------------------


class TestRules:
    def test_all_matching_rules_run_project_first_then_workspace_by_sort_order(self, env, pipeline):
        other = make_project(env["workspace"], env["user"], "OPS")
        ws_late = make_rule(env["workspace"], trigger="manual", sort_order=1, name="ws-1")
        ws_scoped_other = make_rule(env["workspace"], trigger="manual", project_ids=[str(other.id)], name="ws-other")
        ws_scoped = make_rule(
            env["workspace"], trigger="manual", project_ids=[str(env["project"].id)], sort_order=0, name="ws-0"
        )
        p2 = make_rule(env["workspace"], env["project"], trigger="manual", sort_order=2, name="p-2")
        p1 = make_rule(env["workspace"], env["project"], trigger="manual", sort_order=1, name="p-1")
        make_rule(env["workspace"], other, trigger="manual", name="other project")
        make_rule(env["workspace"], env["project"], trigger="manual", is_enabled=False, name="disabled")
        ordered = rules_for(env["workspace"].id, env["project"].id, "manual")
        assert [r.name for r in ordered] == ["p-1", "p-2", "ws-0", "ws-1"]
        assert ws_scoped_other not in ordered
        runs = dispatch(_event(env, ["manual"]))
        assert [run.rule_id for run in runs] == [p1.id, p2.id, ws_scoped.id, ws_late.id]

    def test_rules_of_one_event_do_not_see_each_others_changes(self, env, pipeline):
        make_rule(
            env["workspace"],
            env["project"],
            trigger="manual",
            sort_order=1,
            actions=[{"type": "set_priority", "config": {"priority": "urgent"}}],
        )
        second = make_rule(
            env["workspace"],
            env["project"],
            trigger="manual",
            sort_order=2,
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["urgent"]}]},
            actions=[{"type": "set_state", "config": {"state_id": str(env["states"]["progress"].id)}}],
        )
        dispatch(_event(env, ["manual"]))
        # every rule of one event checks its conditions against the item as it was when the event happened, so
        # the second rule doesn't see the first one's change (chaining goes through the follow-up event instead)
        assert AutomationRun.objects.get(rule=second).status == "no_match"
        assert _reload(env["issue"]).state_id != env["states"]["progress"].id

    def test_trigger_config_mismatch_logs_nothing_and_conditions_log_no_match(self, env, pipeline):
        to_done = make_rule(
            env["workspace"],
            env["project"],
            trigger="state_changed",
            config={
                "to_states": [str(env["states"]["done"].id)],
                "from_states": [],
                "from_groups": [],
                "to_groups": [],
            },
        )
        guarded = make_rule(
            env["workspace"],
            env["project"],
            trigger="state_changed",
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["urgent"]}]},
        )
        _update_state(env, env["states"]["progress"])
        assert not AutomationRun.objects.filter(rule=to_done).exists()
        run = AutomationRun.objects.get(rule=guarded)
        assert run.status == "no_match"
        assert run.actions == []
        guarded.refresh_from_db()
        assert guarded.last_run_status == "no_match" and guarded.run_count == 1 and guarded.last_run_at is not None

    def test_state_changed_from_group_to_state(self, env, pipeline):
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="state_changed",
            config={"from_groups": ["unstarted"], "to_states": [str(env["states"]["progress"].id)]},
            actions=[{"type": "set_priority", "config": {"priority": "high"}}],
        )
        _update_state(env, env["states"]["progress"])
        assert AutomationRun.objects.get(rule=rule).status == "success"
        assert _reload(env["issue"]).priority == "high"

    def test_work_item_updated_fields_filter(self, env, pipeline):
        rule = make_rule(env["workspace"], env["project"], trigger="work_item_updated", config={"fields": ["priority"]})
        _update_state(env, env["states"]["progress"])
        assert not AutomationRun.objects.filter(rule=rule).exists()

    def test_run_log_content(self, env, pipeline):
        rule, run = _manual(env, [{"type": "set_priority", "config": {"priority": "low"}}])
        run.refresh_from_db()
        assert run.rule_id == rule.id
        assert run.issue_id == env["issue"].id
        assert run.trigger_type == "manual"
        assert run.depth == 0
        assert run.duration_ms >= 0
        assert run.event == {"summary": "test", "url": None}
        assert run.error is None

    def test_automation_origin_is_skipped_unless_allowed(self, env, pipeline):
        # rule A changes the state; rule B listens to state changes
        listener = make_rule(
            env["workspace"],
            env["project"],
            trigger="state_changed",
            actions=[{"type": "set_priority", "config": {"priority": "urgent"}}],
        )
        _manual(env, [{"type": "set_state", "config": {"state_id": str(env["states"]["progress"].id)}}])
        run = AutomationRun.objects.get(rule=listener)
        assert run.status == "skipped"
        assert run.depth == 1
        assert "automation" in run.error
        assert _reload(env["issue"]).priority == "none"

        listener.allow_automation_triggers = True
        listener.save()
        _manual(env, [{"type": "set_state", "config": {"state_id": str(env["states"]["review"].id)}}])
        assert AutomationRun.objects.filter(rule=listener, status="success").count() == 1
        assert _reload(env["issue"]).priority == "urgent"

    def test_depth_cap_stops_loops(self, env, pipeline):
        # two rules that keep flipping the priority and allow automation triggers: an infinite loop without the cap
        make_rule(
            env["workspace"],
            env["project"],
            trigger="work_item_updated",
            config={"fields": ["priority"]},
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["high"]}]},
            actions=[{"type": "set_priority", "config": {"priority": "low"}}],
            allow_automation_triggers=True,
            name="high->low",
        )
        make_rule(
            env["workspace"],
            env["project"],
            trigger="work_item_updated",
            config={"fields": ["priority"]},
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["low"]}]},
            actions=[{"type": "set_priority", "config": {"priority": "high"}}],
            allow_automation_triggers=True,
            name="low->high",
        )
        _manual(env, [{"type": "set_priority", "config": {"priority": "high"}}], allow_automation_triggers=True)
        skipped = AutomationRun.objects.filter(status="skipped")
        assert skipped.exists()
        assert all(run.depth == 5 for run in skipped)
        assert "Loop protection" in skipped.first().error
        assert AutomationRun.objects.filter(depth__gt=5).count() == 0
        # conditions are checked against the item as it was when the event happened, so only one of the two rules
        # runs per event: the loop goes one step per level instead of doubling at each level
        for depth in range(1, 5):
            assert AutomationRun.objects.filter(status="success", depth=depth).count() == 1, depth

    def test_rules_of_one_event_see_the_item_as_it_was(self, env, pipeline):
        # the first rule changes the priority; the second, on the same event, must not match the new value
        make_rule(
            env["workspace"],
            env["project"],
            trigger="work_item_updated",
            config={"fields": ["priority"]},
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["high"]}]},
            actions=[{"type": "set_priority", "config": {"priority": "low"}}],
            allow_automation_triggers=True,
            name="first: high->low",
            sort_order=1,
        )
        second = make_rule(
            env["workspace"],
            env["project"],
            trigger="work_item_updated",
            config={"fields": ["priority"]},
            conditions={"match": "all", "items": [{"field": "priority", "operator": "in", "value": ["low"]}]},
            actions=[{"type": "add_comment", "config": {"body": "saw low"}}],
            allow_automation_triggers=True,
            name="second: comment on low",
            sort_order=2,
        )
        _manual(env, [{"type": "set_priority", "config": {"priority": "high"}}], allow_automation_triggers=True)
        # on the "→ high" event (depth 1) the second rule is a no-match; it matches on the next event ("→ low",
        # depth 2), the follow-up the first rule's change caused
        second_runs = AutomationRun.objects.filter(rule=second)
        assert list(second_runs.filter(status="no_match").values_list("depth", flat=True)) == [1]
        assert list(second_runs.filter(status="success").values_list("depth", flat=True)) == [2]

    def test_sub_work_items_completed(self, env, pipeline):
        parent = make_issue(env["project"], env["states"]["progress"], name="Epic")
        first = make_issue(env["project"], env["states"]["todo"], name="Child 1", parent=parent)
        second = make_issue(env["project"], env["states"]["done"], name="Child 2", parent=parent)
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="sub_work_items_completed",
            actions=[{"type": "set_state", "config": {"state_id": str(env["states"]["done"].id)}}],
        )
        env_first = {**env, "issue": first}
        _update_state(env_first, env["states"]["progress"])
        assert not AutomationRun.objects.filter(rule=rule).exists()
        _update_state(env_first, env["states"]["cancelled"])
        run = AutomationRun.objects.get(rule=rule)
        assert run.issue_id == parent.id
        assert _reload(parent).state_id == env["states"]["done"].id
        assert second.parent_id == parent.id


class TestActors:
    def test_bot_is_lazy_hidden_and_reused(self, env):
        assert not User.objects.filter(username=f"automation_bot_{env['workspace'].id}").exists()
        bot = get_automation_bot(env["workspace"].id)
        assert bot.is_bot and bot.bot_type == "AUTOMATION" and bot.display_name == "Automation"
        assert get_automation_bot(env["workspace"].id).id == bot.id
        assert not WorkspaceMember.objects.filter(member=bot).exists()
        assert not ProjectMember.objects.filter(member=bot).exists()

    def test_owner_mode(self, env, pipeline):
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="manual",
            run_as="owner",
            actions=[{"type": "set_priority", "config": {"priority": "high"}}],
            created_by=env["user"],
        )
        [run] = dispatch(_event(env, ["manual"], target_rule_id=str(rule.id)))
        assert run.error is None
        assert IssueActivity.objects.get(issue=env["issue"], field="priority").actor_id == env["user"].id

    def test_owner_without_access_falls_back_to_the_bot(self, env, pipeline):
        owner = make_user(env["workspace"], role=ADMIN)
        add_member(env["project"], owner, role=MEMBER)
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="manual",
            run_as="owner",
            actions=[{"type": "set_priority", "config": {"priority": "high"}}],
            created_by=owner,
        )
        ProjectMember.objects.filter(member=owner).update(is_active=False)
        [run] = dispatch(_event(env, ["manual"], target_rule_id=str(rule.id)))
        assert run.status == "success"
        assert run.error == OWNER_FALLBACK_NOTE
        bot = get_automation_bot(env["workspace"].id)
        assert IssueActivity.objects.get(issue=env["issue"], field="priority").actor_id == bot.id


# ---------------------------------------------------------------------------
# GitHub
# ---------------------------------------------------------------------------

INSTALLATION_ID = 5151
REPO = {"id": 77, "full_name": "acme/web", "html_url": "https://github.com/acme/web", "private": False}
SENDER = {"login": "octocat", "id": 1001, "avatar_url": "https://avatars.example/octocat"}


def _payload(**extra):
    return {"installation": {"id": INSTALLATION_ID}, "repository": dict(REPO), "sender": dict(SENDER), **extra}


def _pr(action, number=9, **extra):
    pull_request = {
        "number": number,
        "title": "WEB-1 Login page",
        "body": "",
        "html_url": f"https://github.com/acme/web/pull/{number}",
        "state": "open",
        "draft": False,
        "merged": False,
        "merged_at": None,
        "user": {"login": "mona", "id": 2002, "avatar_url": "https://avatars.example/mona"},
        "head": {"ref": "feature/login"},
        "base": {"ref": "main"},
        "created_at": "2026-12-09T10:00:00Z",
        "updated_at": "2026-12-09T11:00:00Z",
        **extra,
    }
    return _payload(action=action, number=number, pull_request=pull_request)


class TestGitHub:
    @pytest.fixture
    def installation(self, env):
        return WorkspaceGitHubInstallation.objects.create(
            workspace=env["workspace"], installation_id=INSTALLATION_ID, account_login="acme", installed_by=env["user"]
        )

    def _process(self, event, payload):
        from plane.utils.github_development import process_event

        return process_event(event, payload)

    def test_pull_request_merged_moves_the_item_once(self, env, installation, pipeline):
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_pull_request_merged",
            config={"repositories": ["acme/web"]},
            conditions={
                "match": "all",
                "items": [{"field": "github_base_branch", "operator": "equals", "value": "main"}],
            },
            actions=[{"type": "set_state", "config": {"state_id": str(env["states"]["done"].id)}}],
        )
        merged = _pr("closed", state="closed", merged=True, merged_at="2026-12-09T12:00:00Z")
        assert self._process("pull_request", merged) == "processed"
        assert _reload(env["issue"]).state_id == env["states"]["done"].id
        run = AutomationRun.objects.get(rule=rule)
        assert run.event["url"] == "https://github.com/acme/web/pull/9"
        assert run.event["summary"].startswith("Pull request merged: acme/web#9")
        activity = IssueActivity.objects.get(issue=env["issue"], field="state")
        assert activity.automation["url"] == "https://github.com/acme/web/pull/9"
        link = IssueDevelopmentLink.objects.get(issue=env["issue"], kind="pull_request")
        assert link.metadata["automations"] == {"github_pull_request_merged": [str(rule.id)]}
        assert link.metadata["author_id"] == 2002

        # re-delivered webhook: idempotent, even after someone moved the item back
        Issue.objects.filter(pk=env["issue"].pk).update(state=env["states"]["todo"])
        self._process("pull_request", merged)
        assert _reload(env["issue"]).state_id == env["states"]["todo"].id
        assert AutomationRun.objects.filter(rule=rule).count() == 1

    def test_draft_and_repository_filter(self, env, installation, pipeline):
        opened = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_pull_request_opened",
            actions=[{"type": "set_state", "config": {"state_id": str(env["states"]["progress"].id)}}],
        )
        draft = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_pull_request_draft",
            actions=[{"type": "set_state", "config": {"state_id": str(env["states"]["backlog"].id)}}],
        )
        other_repo = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_pull_request_draft",
            config={"repositories": ["acme/api"]},
            actions=[{"type": "set_priority", "config": {"priority": "urgent"}}],
        )
        self._process("pull_request", _pr("opened", draft=True))
        assert _reload(env["issue"]).state_id == env["states"]["backlog"].id
        assert not AutomationRun.objects.filter(rule=opened).exists()
        assert AutomationRun.objects.filter(rule=draft).count() == 1
        assert not AutomationRun.objects.filter(rule=other_repo).exists()
        assert _reload(env["issue"]).priority == "none"

    def test_branch_and_commit_and_actor(self, env, installation, pipeline):
        from plane.db.models import Account

        Account.objects.create(user=env["user"], provider="github", provider_account_id="1001", access_token="x")
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_branch_created",
            conditions={
                "match": "all",
                "items": [{"field": "actor", "operator": "in", "value": [str(env["user"].id)]}],
            },
            actions=[{"type": "assign", "config": {"mode": "add", "include": ["actor"]}}],
        )
        commit_rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="github_commit_pushed",
            actions=[{"type": "add_comment", "config": {"body": "Pushed on {{event.branch}}: {{event.title}}"}}],
        )
        self._process("create", _payload(ref="WEB-1-login", ref_type="branch"))
        assert AutomationRun.objects.get(rule=rule).status == "success"
        assert snapshot(_reload(env["issue"]))["assignee_ids"] == [str(env["user"].id)]
        self._process(
            "push",
            _payload(
                ref="refs/heads/other",
                commits=[{"id": "a" * 40, "message": "WEB-1 form", "distinct": True, "author": {"username": "x"}}],
                head_commit={"timestamp": "2026-12-09T10:00:00Z"},
            ),
        )
        assert AutomationRun.objects.get(rule=commit_rule).status == "success"
        assert IssueComment.objects.get(issue=env["issue"]).comment_html == "<p>Pushed on other: WEB-1 form</p>"

    @pytest.mark.parametrize("action", ["synchronize", "edited"])
    def test_events_without_a_trigger_do_nothing(self, env, installation, pipeline, action):
        make_rule(env["workspace"], env["project"], trigger="github_pull_request_opened")
        self._process("pull_request", _pr(action))
        assert not AutomationRun.objects.exists()
        assert pipeline["dispatched"] == []
