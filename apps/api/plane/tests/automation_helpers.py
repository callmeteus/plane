# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Builders and a synchronous pipeline shared by the automation tests."""

# Python imports
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from uuid import uuid4

# Module imports
from plane.db.models import AutomationRule, Issue, Project, ProjectMember, State, User, WorkspaceMember

ADMIN, MEMBER, GUEST = 20, 15, 5


def make_user(workspace, email=None, role=MEMBER, display_name=None):
    email = email or f"{uuid4().hex[:8]}@plane.so"
    user = User.objects.create(email=email, username=uuid4().hex, display_name=display_name or email.split("@")[0])
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def make_project(workspace, user, identifier="WEB", name=None, role=ADMIN):
    project = Project.objects.create(
        name=name or identifier.title(), identifier=identifier, workspace=workspace, created_by=user
    )
    ProjectMember.objects.create(project=project, member=user, role=role)
    return project


def add_member(project, user, role=MEMBER):
    return ProjectMember.objects.create(project=project, member=user, role=role)


def make_states(project):
    def state(name, group, **extra):
        return State.objects.create(name=name, color="#000000", group=group, project=project, **extra)

    return {
        "backlog": state("Backlog", "backlog"),
        "todo": state("Todo", "unstarted", default=True),
        "progress": state("In Progress", "started"),
        "review": state("In Review", "started"),
        "done": state("Done", "completed"),
        "cancelled": state("Cancelled", "cancelled"),
    }


def make_issue(project, state=None, name="Login page", **extra):
    issue = Issue(name=name, project=project, workspace=project.workspace, state=state, **extra)
    issue.save()
    return issue


def make_rule(
    workspace, project=None, trigger="work_item_created", config=None, conditions=None, actions=None, **extra
):
    created_by = extra.pop("created_by", None)
    rule = AutomationRule(
        workspace=workspace,
        project=project,
        scope=AutomationRule.SCOPE_PROJECT if project is not None else AutomationRule.SCOPE_WORKSPACE,
        name=extra.pop("name", f"Rule {uuid4().hex[:6]}"),
        trigger_type=trigger,
        trigger_config=config or {},
        conditions=conditions or {"match": "all", "items": []},
        actions=actions or [],
        **extra,
    )
    # BaseModel.save() takes created_by from the request user; tests have none
    rule.save(created_by_id=created_by.id if created_by else None)
    return rule


@contextmanager
def sync_pipeline():
    """Run the automation pipeline synchronously: ``on_commit`` callbacks run at once, ``issue_activity`` runs
    inline (so its automation events are emitted), ``automation_dispatch`` runs the engine inline. Notifications,
    outgoing webhooks and redis are mocked. Yields the mocks."""
    from plane.bgtasks.automation_task import automation_dispatch
    from plane.bgtasks.issue_activities_task import issue_activity
    from plane.utils.automation.engine import dispatch

    dispatched = []

    def run_dispatch(event):
        dispatched.append(event)
        dispatch(event)

    def run_activity(**kwargs):
        issue_activity(**kwargs)

    with (
        patch("django.db.transaction.on_commit", side_effect=lambda fn, *a, **k: fn()),
        patch.object(issue_activity, "delay", side_effect=run_activity) as activity_delay,
        patch.object(automation_dispatch, "delay", side_effect=run_dispatch),
        patch("plane.bgtasks.notification_task.notifications.delay") as notifications_delay,
        patch("plane.bgtasks.webhook_task.model_activity.delay") as model_activity_delay,
        patch("plane.bgtasks.issue_activities_task.redis_instance", return_value=MagicMock()),
    ):
        yield {
            "dispatched": dispatched,
            "issue_activity": activity_delay,
            "notifications": notifications_delay,
            "model_activity": model_activity_delay,
        }
