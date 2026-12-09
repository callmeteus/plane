# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub automations: trigger mapping, rule matching, idempotency and how the state change is applied.

Events go through ``process_event`` (what the webhook Celery task runs), so these tests cover the whole path
from a GitHub payload to the work item's new state. The settings API is covered by
``tests/contract/app/test_github_automations_app.py``.
"""

from unittest.mock import patch

import pytest

from plane.bgtasks.issue_activities_task import GITHUB_AUTOMATION_STATE_COMMENT, issue_activity
from plane.db.models import (
    Account,
    Issue,
    IssueActivity,
    IssueDevelopmentLink,
    Project,
    ProjectGitHubAutomation,
    ProjectMember,
    State,
    User,
    WorkspaceGitHubInstallation,
    WorkspaceMember,
)
from plane.utils.github_automations import trigger_for
from plane.utils.github_development import process_event

INSTALLATION_ID = 5151
REPO = {"id": 77, "full_name": "acme/web", "html_url": "https://github.com/acme/web", "private": False}
SENDER = {"login": "octocat", "id": 1001, "avatar_url": "https://avatars.example/octocat"}
PR_URL = "https://github.com/acme/web/pull/9"

Rule = ProjectGitHubAutomation


# ---------------------------------------------------------------------------
# Trigger mapping
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestTriggerFor:
    @pytest.mark.parametrize(
        "kind,action,link_state,expected",
        [
            ("branch", "created", "active", "branch_created"),
            ("branch", "pushed", "active", None),
            ("branch", "deleted", "deleted", None),
            ("commit", "pushed", "", "commit_pushed"),
            ("pull_request", "opened", "open", "pull_request_opened"),
            # a pull request opened as a draft is a draft, not "opened"
            ("pull_request", "opened", "draft", "pull_request_draft"),
            ("pull_request", "converted_to_draft", "draft", "pull_request_draft"),
            ("pull_request", "ready_for_review", "open", "pull_request_ready_for_review"),
            ("pull_request", "merged", "merged", "pull_request_merged"),
            ("pull_request", "closed", "closed", "pull_request_closed"),
            ("pull_request", "reopened", "open", "pull_request_reopened"),
            ("pull_request", "synchronize", "open", None),
            ("pull_request", "edited", "open", None),
            ("issue", "opened", "", None),
        ],
    )
    def test_mapping(self, kind, action, link_state, expected):
        assert trigger_for(kind, action, link_state) == expected


# ---------------------------------------------------------------------------
# Database-backed processing
# ---------------------------------------------------------------------------


def _state(project, name, group, **extra):
    return State.objects.create(name=name, color="#000000", group=group, project=project, **extra)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Web", identifier="WEB", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        "backlog": _state(project, "Backlog", "backlog"),
        "todo": _state(project, "Todo", "unstarted", default=True),
        "progress": _state(project, "In Progress", "started"),
        "review": _state(project, "In Review", "started"),
        "done": _state(project, "Done", "completed"),
        "cancelled": _state(project, "Cancelled", "cancelled"),
    }


@pytest.fixture
def issue(project, states):
    issue = Issue(name="Login page", project=project, workspace=project.workspace, state=states["todo"])
    issue.save()
    return issue


@pytest.fixture
def installation(db, workspace, create_user):
    return WorkspaceGitHubInstallation.objects.create(
        workspace=workspace,
        installation_id=INSTALLATION_ID,
        account_login="acme",
        account_type="Organization",
        installed_by=create_user,
    )


@pytest.fixture
def tasks():
    """The Celery tasks the state change queues, mocked (``.delay`` records the calls)."""
    with (
        patch("plane.bgtasks.issue_activities_task.issue_activity") as activity,
        patch("plane.bgtasks.webhook_task.model_activity") as model_activity,
    ):
        yield activity, model_activity


@pytest.fixture
def run(django_capture_on_commit_callbacks):
    """Process an event and run the on_commit callbacks (where the activity tasks are queued)."""

    def _run(event, payload):
        with django_capture_on_commit_callbacks(execute=True):
            return process_event(event, payload)

    return _run


def _rule(project, trigger, to_state, **extra):
    return Rule.objects.create(project=project, trigger=trigger, to_state=to_state, **extra)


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


def _merged(number=9):
    return _pr("closed", number=number, state="closed", merged=True, merged_at="2026-12-09T12:00:00Z")


def _state_of(issue):
    return Issue.objects.get(pk=issue.pk).state_id


@pytest.mark.unit
@pytest.mark.django_db
class TestRuleApplication:
    def test_pull_request_opened_moves_the_work_item(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        assert run("pull_request", _pr("opened")) == "processed"
        assert _state_of(issue) == states["progress"].id

        activity, model_activity = tasks
        activity.delay.assert_called_once()
        kwargs = activity.delay.call_args.kwargs
        assert kwargs["type"] == "issue.activity.updated"
        assert kwargs["github_automation"]["url"] == PR_URL
        assert kwargs["github_automation"]["trigger"] == "pull_request_opened"
        assert kwargs["notification"] is True
        model_activity.delay.assert_called_once()
        assert model_activity.delay.call_args.kwargs["requested_data"] == {"state_id": str(states["progress"].id)}

    def test_draft_pull_request_fires_the_draft_trigger_only(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        _rule(project, Rule.TRIGGER_PULL_REQUEST_DRAFT, states["backlog"])
        run("pull_request", _pr("opened", draft=True))
        assert _state_of(issue) == states["backlog"].id

    def test_ready_for_review(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_READY_FOR_REVIEW, states["review"])
        run("pull_request", _pr("opened", draft=True))
        assert _state_of(issue) == states["todo"].id
        run("pull_request", _pr("ready_for_review"))
        assert _state_of(issue) == states["review"].id

    def test_closed_without_merge_and_merged_are_different_triggers(
        self, installation, issue, states, project, tasks, run
    ):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_CLOSED, states["cancelled"])
        run("pull_request", _merged())
        assert _state_of(issue) == states["todo"].id
        run("pull_request", _pr("closed", number=10, state="closed"))
        assert _state_of(issue) == states["cancelled"].id

    def test_reopened(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_REOPENED, states["review"])
        run("pull_request", _pr("reopened"))
        assert _state_of(issue) == states["review"].id

    def test_branch_created_and_commit_pushed(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_BRANCH_CREATED, states["progress"])
        _rule(project, Rule.TRIGGER_COMMIT_PUSHED, states["review"], from_state_groups=["started"])
        run("create", _payload(ref="WEB-1-login", ref_type="branch"))
        assert _state_of(issue) == states["progress"].id
        run(
            "push",
            _payload(
                ref="refs/heads/other",
                commits=[{"id": "a" * 40, "message": "WEB-1 form", "distinct": True, "author": {"username": "x"}}],
                head_commit={"timestamp": "2026-12-09T10:00:00Z"},
            ),
        )
        assert _state_of(issue) == states["review"].id

    @pytest.mark.parametrize("action", ["synchronize", "edited"])
    def test_events_without_a_trigger_do_nothing(self, installation, issue, states, project, tasks, run, action):
        for trigger, _ in Rule.TRIGGER_CHOICES:
            _rule(project, trigger, states["done"])
        run("pull_request", _pr(action))
        assert _state_of(issue) == states["todo"].id
        run("delete", _payload(ref="WEB-1", ref_type="branch"))
        assert _state_of(issue) == states["todo"].id

    def test_merged_sets_completed_at_and_records_the_activity(
        self, installation, issue, states, project, tasks, run, create_user
    ):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_MERGED, states["done"])
        run("pull_request", _merged())
        issue.refresh_from_db()
        assert issue.state_id == states["done"].id
        assert issue.completed_at is not None
        # created_by is kept, updated_by is the actor (here: the user who installed the app)
        assert issue.created_by_id is None or issue.created_by_id == create_user.id
        assert issue.updated_by_id == create_user.id

        # run the queued activity task for real
        activity, _ = tasks
        issue_activity(**{**activity.delay.call_args.kwargs, "notification": False, "origin": None})
        [state_activity] = IssueActivity.objects.filter(issue=issue, field="state")
        assert state_activity.old_value == "Todo"
        assert state_activity.new_value == "Done"
        assert state_activity.new_identifier == states["done"].id
        assert state_activity.comment == GITHUB_AUTOMATION_STATE_COMMENT
        assert state_activity.attachments == [PR_URL]
        assert state_activity.actor_id == create_user.id

    def test_no_rules_no_change(self, installation, issue, states, tasks, run):
        run("pull_request", _merged())
        assert _state_of(issue) == states["todo"].id
        tasks[0].delay.assert_not_called()


@pytest.mark.unit
@pytest.mark.django_db
class TestRuleSelection:
    def test_conditions_on_states(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"], from_state_ids=[str(states["backlog"].id)])
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["todo"].id

        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["review"], from_state_ids=[str(states["todo"].id)])
        run("pull_request", _pr("opened", number=11))
        assert _state_of(issue) == states["review"].id

    def test_conditions_on_groups(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_MERGED, states["done"], from_state_groups=["started"])
        run("pull_request", _merged())
        assert _state_of(issue) == states["todo"].id

        _rule(project, Rule.TRIGGER_PULL_REQUEST_MERGED, states["done"], from_state_groups=["backlog", "unstarted"])
        run("pull_request", _merged(number=12))
        assert _state_of(issue) == states["done"].id

    def test_states_and_groups_must_both_match(self, installation, issue, states, project, tasks, run):
        _rule(
            project,
            Rule.TRIGGER_PULL_REQUEST_OPENED,
            states["progress"],
            from_state_ids=[str(states["todo"].id)],
            from_state_groups=["backlog"],
        )
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["todo"].id

    def test_first_matching_rule_wins(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["review"], sort_order=2000)
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"], sort_order=1000)
        # does not match: skipped
        _rule(
            project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["done"], sort_order=500, from_state_groups=["completed"]
        )
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["progress"].id

    def test_first_match_already_in_target_stops(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["todo"], sort_order=1)
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"], sort_order=2)
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["todo"].id
        tasks[0].delay.assert_not_called()

    def test_disabled_rules_are_ignored(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["done"], sort_order=1, is_enabled=False)
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"], sort_order=2)
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["progress"].id

    def test_rules_of_other_projects_and_cross_project_targets_are_ignored(
        self, installation, issue, states, project, workspace, tasks, run
    ):
        other = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
        other_done = _state(other, "Done", "completed")
        _rule(other, Rule.TRIGGER_PULL_REQUEST_OPENED, other_done)
        # a target state from another project (only possible through the ORM): never applied
        Rule.objects.create(project=project, trigger=Rule.TRIGGER_PULL_REQUEST_OPENED, to_state=other_done)
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["todo"].id


@pytest.mark.unit
@pytest.mark.django_db
class TestIdempotency:
    def test_redelivered_event_does_not_move_the_work_item_again(
        self, installation, issue, states, project, tasks, run
    ):
        rule = _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["progress"].id
        link = IssueDevelopmentLink.objects.get(issue=issue, kind="pull_request")
        assert link.metadata["automations"] == {"pull_request_opened": [str(rule.id)]}

        # someone moves it back by hand; the same delivery arrives again
        Issue.objects.filter(pk=issue.pk).update(state=states["todo"])
        run("pull_request", _pr("opened"))
        assert _state_of(issue) == states["todo"].id
        assert tasks[0].delay.call_count == 1

        # the link keeps the applied rules when the webhook updates it
        run("pull_request", _pr("edited", title="WEB-1 Login page v2"))
        link.refresh_from_db()
        assert link.metadata["automations"] == {"pull_request_opened": [str(rule.id)]}
        assert link.title == "WEB-1 Login page v2"

    def test_another_pull_request_applies_again(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        Issue.objects.filter(pk=issue.pk).update(state=states["todo"])
        run("pull_request", _pr("opened", number=20))
        assert _state_of(issue) == states["progress"].id

    def test_errors_never_stop_processing(self, installation, issue, states, project, tasks, run):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        with patch("plane.utils.github_automations._change_state", side_effect=RuntimeError("boom")):
            assert run("pull_request", _pr("opened")) == "processed"
        # the link is saved, the state unchanged and nothing marked as applied
        link = IssueDevelopmentLink.objects.get(issue=issue, kind="pull_request")
        assert "automations" not in link.metadata
        assert _state_of(issue) == states["todo"].id


@pytest.mark.unit
@pytest.mark.django_db
class TestActor:
    def _actor(self, tasks):
        return tasks[0].delay.call_args.kwargs["actor_id"]

    def test_github_author_signed_in_to_plane(self, installation, issue, states, project, workspace, tasks, run):
        mona = User.objects.create(email="mona@example.com", username="mona")
        WorkspaceMember.objects.create(workspace=workspace, member=mona, role=15)
        ProjectMember.objects.create(project=project, member=mona, role=15)
        Account.objects.create(user=mona, provider="github", provider_account_id="2002", access_token="x")
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        assert self._actor(tasks) == str(mona.id)
        assert Issue.objects.get(pk=issue.pk).updated_by_id == mona.id

    def test_author_who_is_a_guest_is_not_used(
        self, installation, issue, states, project, workspace, tasks, run, create_user
    ):
        mona = User.objects.create(email="mona@example.com", username="mona")
        ProjectMember.objects.create(project=project, member=mona, role=5)
        Account.objects.create(user=mona, provider="github", provider_account_id="2002", access_token="x")
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        assert self._actor(tasks) == str(create_user.id)

    def test_workspace_bot_before_the_installer(
        self, installation, issue, states, project, workspace, tasks, run, create_bot_user
    ):
        WorkspaceMember.objects.create(workspace=workspace, member=create_bot_user, role=20)
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        assert self._actor(tasks) == str(create_bot_user.id)

    def test_installer_then_project_creator(self, installation, issue, states, project, tasks, run, create_user):
        _rule(project, Rule.TRIGGER_PULL_REQUEST_OPENED, states["progress"])
        run("pull_request", _pr("opened"))
        assert self._actor(tasks) == str(create_user.id)

        WorkspaceGitHubInstallation.objects.filter(pk=installation.pk).update(installed_by=None)
        Issue.objects.filter(pk=issue.pk).update(state=states["todo"])
        run("pull_request", _pr("opened", number=30))
        # project.created_by
        assert self._actor(tasks) == str(create_user.id)
        assert _state_of(issue) == states["progress"].id
