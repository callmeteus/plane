# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""How work item activities and GitHub development events become automation events.

Activities go through the real ``issue_activity`` task with the payloads the views send; the queued
``automation_dispatch`` calls are captured.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from plane.bgtasks.automation_task import automation_dispatch
from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import (
    Account,
    Cycle,
    CycleIssue,
    IssueActivity,
    IssueComment,
    IssueDevelopmentLink,
    Label,
    Module,
)
from plane.tests.automation_helpers import add_member, make_issue, make_project, make_rule, make_states, make_user
from plane.utils.automation.events import build_github_event, github_trigger_for

pytestmark = pytest.mark.unit


@pytest.fixture
def env(db, workspace, create_user):
    project = make_project(workspace, create_user, "WEB")
    states = make_states(project)
    issue = make_issue(project, states["todo"])
    return {"project": project, "states": states, "issue": issue, "user": create_user, "workspace": workspace}


@pytest.fixture
def queued():
    events = []
    with (
        patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn()),
        patch.object(automation_dispatch, "delay", side_effect=events.append),
        patch("plane.bgtasks.issue_activities_task.redis_instance", return_value=MagicMock()),
    ):
        yield events


def _activity(env, type, requested_data, current_instance=None, issue_id=None, automation=None):
    issue_activity(
        type=type,
        requested_data=json.dumps(requested_data) if requested_data is not None else None,
        current_instance=json.dumps(current_instance) if current_instance is not None else None,
        issue_id=str(issue_id or env["issue"].id) if issue_id is not False else None,
        actor_id=str(env["user"].id),
        project_id=str(env["project"].id),
        epoch=int(timezone.now().timestamp()),
        notification=False,
        automation=automation,
    )


def _any_rule(env, trigger):
    return make_rule(env["workspace"], env["project"], trigger=trigger)


class TestActivityEvents:
    def test_nothing_is_queued_without_rules(self, env, queued):
        _activity(env, "issue.activity.created", {"name": "x"})
        _activity(env, "issue.activity.updated", {"priority": "high"}, {"priority": "none"})
        assert queued == []

    def test_disabled_rules_do_not_count(self, env, queued):
        make_rule(env["workspace"], env["project"], trigger="work_item_created", is_enabled=False)
        _activity(env, "issue.activity.created", {"name": "x"})
        assert queued == []

    def test_created(self, env, queued):
        _any_rule(env, "work_item_created")
        _activity(env, "issue.activity.created", {"name": "x"})
        [event] = queued
        assert event["triggers"] == ["work_item_created"]
        assert event["issue_id"] == str(env["issue"].id)
        assert event["project_id"] == str(env["project"].id)
        assert event["actor_id"] == str(env["user"].id)
        assert event["origin"] == "user" and event["depth"] == 0 and event["rule_id"] is None

    def test_state_change(self, env, queued):
        _any_rule(env, "state_changed")
        todo, done = env["states"]["todo"], env["states"]["done"]
        _activity(env, "issue.activity.updated", {"state_id": str(done.id)}, {"state_id": str(todo.id)})
        [event] = queued
        assert event["triggers"] == ["work_item_updated", "state_changed"]
        assert event["changes"]["state"] == {"old": str(todo.id), "new": str(done.id)}

    def test_sub_work_items_completed_rules_listen_to_state_changes(self, env, queued):
        _any_rule(env, "sub_work_items_completed")
        todo, done = env["states"]["todo"], env["states"]["done"]
        _activity(env, "issue.activity.updated", {"state_id": str(done.id)}, {"state_id": str(todo.id)})
        assert queued[0]["triggers"] == ["work_item_updated", "state_changed"]

    def test_updated_fields(self, env, queued):
        _any_rule(env, "work_item_updated")
        label = Label.objects.create(name="bug", project=env["project"], workspace=env["workspace"])
        other = make_user(env["workspace"])
        add_member(env["project"], other)
        _activity(
            env,
            "issue.activity.updated",
            {
                "priority": "high",
                "label_ids": [str(label.id)],
                "assignee_ids": [str(other.id)],
                "target_date": "2027-01-10",
                "name": "Renamed",
                "description_html": "<p>new</p>",
            },
            {
                "priority": "none",
                "label_ids": [],
                "assignee_ids": [],
                "target_date": None,
                "name": "Login page",
                "description_html": "<p>old</p>",
            },
        )
        [event] = queued
        assert event["triggers"] == ["work_item_updated"]
        assert set(event["changes"]) == {"priority", "labels", "assignees", "target_date", "name", "description"}
        assert event["changes"]["labels"] == {"added": [str(label.id)], "removed": []}
        assert event["changes"]["assignees"] == {"added": [str(other.id)], "removed": []}
        assert event["changes"]["priority"] == {"old": "none", "new": "high"}

    def test_unchanged_update_queues_nothing(self, env, queued):
        _any_rule(env, "work_item_updated")
        _activity(env, "issue.activity.updated", {"priority": "none"}, {"priority": "none"})
        assert queued == []

    def test_comment(self, env, queued):
        _any_rule(env, "comment_created")
        comment = IssueComment.objects.create(
            issue=env["issue"], project=env["project"], workspace=env["workspace"], comment_html="<p>hi</p>"
        )
        _activity(env, "comment.activity.created", {"id": str(comment.id), "comment_html": "<p>hi</p>"})
        [event] = queued
        assert event["triggers"] == ["comment_created"]
        assert event["comment_id"] == str(comment.id)

    def test_cycle_and_module(self, env, queued):
        from django.core import serializers

        _any_rule(env, "work_item_updated")
        cycle = Cycle.objects.create(
            name="C1", project=env["project"], workspace=env["workspace"], owned_by=env["user"]
        )
        record = CycleIssue.objects.create(
            cycle=cycle, issue=env["issue"], project=env["project"], workspace=env["workspace"]
        )
        _activity(
            env,
            "cycle.activity.created",
            {"cycles_list": [str(env["issue"].id)]},
            {"updated_cycle_issues": [], "created_cycle_issues": serializers.serialize("json", [record])},
            issue_id=False,
        )
        module = Module.objects.create(name="M1", project=env["project"], workspace=env["workspace"])
        _activity(env, "module.activity.created", {"module_id": str(module.id)})
        assert [e["changes"] for e in queued] == [
            {"cycle": {"added": [str(cycle.id)], "removed": []}},
            {"module": {"added": [str(module.id)], "removed": []}},
        ]
        assert all(e["issue_id"] == str(env["issue"].id) for e in queued)

    def test_automation_marker_sets_origin_depth_and_marks_activities(self, env, queued):
        _any_rule(env, "work_item_updated")
        marker = {"rule_id": "r1", "rule_name": "Triage", "url": "https://github.com/acme/web/pull/9", "depth": 2}
        _activity(env, "issue.activity.updated", {"priority": "high"}, {"priority": "none"}, automation=marker)
        [event] = queued
        assert event["origin"] == "automation"
        assert event["depth"] == 2
        assert event["rule_id"] == "r1"
        activity = IssueActivity.objects.get(issue=env["issue"], field="priority")
        assert activity.automation == {
            "rule_id": "r1",
            "rule_name": "Triage",
            "url": "https://github.com/acme/web/pull/9",
        }

    def test_api_exposes_the_marker_as_an_attachments_entry(self, env, queued):
        from plane.app.serializers import IssueActivitySerializer

        marker = {"rule_id": "r1", "rule_name": "Triage", "url": None, "depth": 1}
        _activity(env, "issue.activity.updated", {"priority": "high"}, {"priority": "none"}, automation=marker)
        data = IssueActivitySerializer(IssueActivity.objects.get(issue=env["issue"], field="priority")).data
        assert data["attachments"] == [{"automation": {"rule_id": "r1", "rule_name": "Triage", "url": None}}]
        assert data["automation"] == {"rule_id": "r1", "rule_name": "Triage", "url": None}
        _activity(env, "issue.activity.updated", {"name": "Renamed"}, {"name": "Login page"})
        plain = IssueActivitySerializer(IssueActivity.objects.get(issue=env["issue"], field="name")).data
        assert plain["attachments"] == []

    def test_marker_url_must_be_https_and_created_activity_is_marked(self, env, queued):
        marker = {"rule_id": "r1", "rule_name": "Sub", "url": "javascript:alert(1)", "depth": 1}
        _activity(env, "issue.activity.created", {"name": "x"}, automation=marker)
        created = IssueActivity.objects.get(issue=env["issue"], verb="created", field__isnull=True)
        assert created.automation == {"rule_id": "r1", "rule_name": "Sub", "url": None}

    def test_user_activities_are_not_marked(self, env, queued):
        _activity(env, "issue.activity.updated", {"priority": "high"}, {"priority": "none"})
        assert IssueActivity.objects.get(issue=env["issue"], field="priority").automation is None


class TestGitHubTriggers:
    @pytest.mark.parametrize(
        "kind,action,link_state,expected",
        [
            ("branch", "created", "active", "github_branch_created"),
            ("branch", "pushed", "active", None),
            ("branch", "deleted", "deleted", None),
            ("commit", "pushed", "", "github_commit_pushed"),
            ("pull_request", "opened", "open", "github_pull_request_opened"),
            ("pull_request", "opened", "draft", "github_pull_request_draft"),
            ("pull_request", "converted_to_draft", "draft", "github_pull_request_draft"),
            ("pull_request", "ready_for_review", "open", "github_pull_request_ready_for_review"),
            ("pull_request", "merged", "merged", "github_pull_request_merged"),
            ("pull_request", "closed", "closed", "github_pull_request_closed"),
            ("pull_request", "reopened", "open", "github_pull_request_reopened"),
            ("pull_request", "synchronize", "open", None),
            ("pull_request", "edited", "open", None),
            ("issue", "opened", "", None),
        ],
    )
    def test_mapping(self, kind, action, link_state, expected):
        assert github_trigger_for(kind, action, link_state) == expected

    def test_event_payload_and_actor(self, env):
        github_user = make_user(env["workspace"])
        add_member(env["project"], github_user)
        Account.objects.create(user=github_user, provider="github", provider_account_id="2002", access_token="x")
        link = IssueDevelopmentLink.objects.create(
            issue=env["issue"],
            project=env["project"],
            workspace=env["workspace"],
            kind="pull_request",
            repository_full_name="acme/web",
            external_id="9",
            url="https://github.com/acme/web/pull/9",
            title="WEB-1 Login",
            state="merged",
            metadata={"head_ref": "feature/login", "base_ref": "main", "author_id": 2002},
        )
        event = build_github_event(env["workspace"], env["issue"], "pull_request", "merged", link)
        assert event["triggers"] == ["github_pull_request_merged"]
        assert event["actor_id"] == str(github_user.id)
        assert event["url"] == "https://github.com/acme/web/pull/9"
        assert event["github"] == {
            "kind": "pull_request",
            "action": "merged",
            "repository": "acme/web",
            "title": "WEB-1 Login",
            "branch": "feature/login",
            "base_branch": "main",
            "link_id": str(link.id),
        }
        assert event["summary"].startswith("Pull request merged: acme/web#9")

        # the GitHub author is not a member of the project: no actor
        link.metadata = {"author_id": 9999}
        assert build_github_event(env["workspace"], env["issue"], "pull_request", "merged", link)["actor_id"] is None
        assert build_github_event(env["workspace"], env["issue"], "pull_request", "edited", link) is None
