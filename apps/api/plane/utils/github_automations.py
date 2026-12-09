# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project GitHub automations: move a work item to a state when something happens on GitHub.

Nothing is hardcoded: each project configures its own rules (``ProjectGitHubAutomation``, Project settings →
Automations → GitHub). :func:`run_automations` is called by ``plane.utils.github_events`` for every development
link a webhook created or updated:

1. the ``(kind, action)`` of the event is mapped to a trigger (:func:`trigger_for`); events without a trigger
   (pull request ``edited`` / ``synchronize``, branch ``pushed`` / ``deleted``) do nothing;
2. the enabled rules of the work item's project with that trigger are taken in ``sort_order`` and the FIRST one
   whose conditions match the work item's current state is selected (``from_state_ids`` and
   ``from_state_groups``, each ignored when empty). Later rules are never looked at, even when the selected
   rule ends up doing nothing;
3. nothing happens when the work item already is in the rule's target state, or when that rule was already
   applied for this link and trigger (recorded in ``IssueDevelopmentLink.metadata["automations"]``, so a
   re-delivered webhook never moves the work item again);
4. otherwise the state is changed the way the app does it when a user changes it
   (``IssueCreateSerializer`` + ``issue_activity`` + ``model_activity``), so ``completed_at``, the activity
   feed, notifications and outgoing webhooks behave the same. The activity says it came from the GitHub
   automation and carries the branch / commit / pull request URL.

The actor is the Plane user who signed in with the GitHub account that authored the event (when they are a
member of the project), else the workspace's bot user, else the user who installed the GitHub App, else the
project's creator.
"""

# Python imports
import json
import logging

# Django imports
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

# Third party imports
from crum import impersonate

# Module imports
from plane.db.models import (
    Account,
    Issue,
    IssueDevelopmentLink,
    ProjectGitHubAutomation,
    ProjectMember,
    WorkspaceGitHubInstallation,
    WorkspaceMember,
)

logger = logging.getLogger("plane.worker")

# IssueDevelopmentLink.metadata key holding {trigger: [rule ids applied for this link]}
APPLIED_METADATA_KEY = "automations"

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled", "triage")

Rule = ProjectGitHubAutomation

PULL_REQUEST_TRIGGERS = {
    "converted_to_draft": Rule.TRIGGER_PULL_REQUEST_DRAFT,
    "ready_for_review": Rule.TRIGGER_PULL_REQUEST_READY_FOR_REVIEW,
    "merged": Rule.TRIGGER_PULL_REQUEST_MERGED,
    "closed": Rule.TRIGGER_PULL_REQUEST_CLOSED,
    "reopened": Rule.TRIGGER_PULL_REQUEST_REOPENED,
}

# Members and admins can change states; guests can't, so they are never used as the actor
ACTOR_MIN_PROJECT_ROLE = 15


def trigger_for(kind, action, link_state=""):
    """The automation trigger of a development event, or None when it has none.

    A pull request opened as a draft fires ``pull_request_draft`` (not ``pull_request_opened``); it fires
    ``pull_request_ready_for_review`` once it leaves the draft state. ``closed`` is only reported for pull
    requests closed without merging (merged ones report ``merged``).
    """
    if kind == IssueDevelopmentLink.KIND_BRANCH:
        return Rule.TRIGGER_BRANCH_CREATED if action == "created" else None
    if kind == IssueDevelopmentLink.KIND_COMMIT:
        return Rule.TRIGGER_COMMIT_PUSHED if action == "pushed" else None
    if kind == IssueDevelopmentLink.KIND_PULL_REQUEST:
        if action == "opened":
            if link_state == IssueDevelopmentLink.STATE_DRAFT:
                return Rule.TRIGGER_PULL_REQUEST_DRAFT
            return Rule.TRIGGER_PULL_REQUEST_OPENED
        return PULL_REQUEST_TRIGGERS.get(action)
    return None


def rule_matches(rule, state):
    """Whether the work item's current ``state`` satisfies the rule's conditions (empty = any)."""
    if rule.from_state_ids and (state is None or str(state.id) not in {str(i) for i in rule.from_state_ids}):
        return False
    if rule.from_state_groups and (state is None or state.group not in rule.from_state_groups):
        return False
    return True


def select_rule(rules, state):
    """The first rule (in order) whose conditions match, or None."""
    for rule in rules:
        if rule_matches(rule, state):
            return rule
    return None


def _github_user_id(link):
    value = (link.metadata or {}).get("author_id")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def resolve_actor(workspace, issue, link):
    """Who the state change is attributed to (see the module docstring), or None."""
    github_user_id = _github_user_id(link)
    if github_user_id is not None:
        user_ids = Account.objects.filter(provider="github", provider_account_id=str(github_user_id)).values_list(
            "user_id", flat=True
        )
        member = (
            ProjectMember.objects.filter(
                project_id=issue.project_id,
                member_id__in=list(user_ids),
                is_active=True,
                role__gte=ACTOR_MIN_PROJECT_ROLE,
                member__is_active=True,
            )
            .select_related("member")
            .first()
        )
        if member is not None:
            return member.member

    bot = (
        WorkspaceMember.objects.filter(
            workspace_id=workspace.id, is_active=True, member__is_bot=True, member__is_active=True
        )
        .select_related("member")
        .order_by("created_at")
        .first()
    )
    if bot is not None:
        return bot.member

    installation = (
        WorkspaceGitHubInstallation.objects.filter(
            workspace_id=workspace.id, installed_by__isnull=False, installed_by__is_active=True
        )
        .select_related("installed_by")
        .first()
    )
    if installation is not None:
        return installation.installed_by

    return issue.project.created_by or workspace.owner


def _origin():
    return settings.APP_BASE_URL or settings.WEB_URL or None


def _change_state(issue, to_state, actor):
    """Move ``issue`` to ``to_state`` like ``IssueViewSet.partial_update`` does; returns the previous
    instance (JSON) for the activity."""
    # Imported here: plane.app pulls in the views, which import the GitHub webhook processing
    from plane.app.serializers import IssueCreateSerializer, IssueDetailSerializer

    current_instance = json.dumps(IssueDetailSerializer(issue).data, cls=DjangoJSONEncoder)
    serializer = IssueCreateSerializer(
        issue, data={"state_id": str(to_state.id)}, partial=True, context={"project_id": issue.project_id}
    )
    serializer.is_valid(raise_exception=True)
    # BaseModel.save() takes created_by / updated_by from the current user; there is none in the worker
    with impersonate(actor):
        serializer.save()
    return current_instance


def _record_state_change(workspace, issue, to_state, actor, current_instance, rule, trigger, link):
    from plane.bgtasks.issue_activities_task import issue_activity
    from plane.bgtasks.webhook_task import model_activity

    requested_data = {"state_id": str(to_state.id)}
    origin = _origin()
    issue_activity.delay(
        type="issue.activity.updated",
        requested_data=json.dumps(requested_data),
        actor_id=str(actor.id),
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        current_instance=current_instance,
        epoch=int(timezone.now().timestamp()),
        notification=True,
        origin=origin,
        # marks the state activity as made by the automation, with the link URL
        github_automation={
            "rule_id": str(rule.id),
            "trigger": trigger,
            "kind": link.kind,
            "repository": link.repository_full_name,
            "external_id": link.external_id,
            "url": link.url,
        },
    )
    model_activity.delay(
        model_name="issue",
        model_id=str(issue.id),
        requested_data=requested_data,
        current_instance=current_instance,
        actor_id=str(actor.id),
        slug=workspace.slug,
        origin=origin,
    )


def run_automations(workspace, issue, kind, action, link):
    """Apply the project's first matching GitHub automation for this event. Returns the applied rule or None."""
    trigger = trigger_for(kind, action, link.state)
    if trigger is None:
        return None

    rules = list(
        ProjectGitHubAutomation.objects.filter(
            project_id=issue.project_id,
            trigger=trigger,
            is_enabled=True,
            to_state__project_id=issue.project_id,
            to_state__deleted_at__isnull=True,
        )
        .select_related("to_state")
        .order_by("sort_order", "created_at")
    )
    if not rules:
        return None

    with transaction.atomic():
        # Locks serialize concurrent deliveries for the same link / work item
        locked_link = IssueDevelopmentLink.objects.select_for_update().filter(pk=link.pk).first()
        current = Issue.issue_objects.select_for_update(of=("self",)).filter(pk=issue.pk).first()
        if locked_link is None or current is None:
            return None

        rule = select_rule(rules, current.state)
        if rule is None:
            return None
        metadata = dict(locked_link.metadata or {})
        applied = {key: list(value) for key, value in dict(metadata.get(APPLIED_METADATA_KEY) or {}).items()}
        if str(rule.id) in applied.get(trigger, []):
            return None  # already applied for this link: a re-delivered or repeated event
        if current.state_id == rule.to_state_id:
            return None

        actor = resolve_actor(workspace, current, locked_link)
        if actor is None:
            logger.warning("GitHub automation skipped: no actor", extra={"rule_id": str(rule.id)})
            return None

        current_instance = _change_state(current, rule.to_state, actor)
        applied[trigger] = [*applied.get(trigger, []), str(rule.id)]
        metadata[APPLIED_METADATA_KEY] = applied
        # update(): BaseModel.save() would clear created_by without a current user
        IssueDevelopmentLink.objects.filter(pk=link.pk).update(metadata=metadata)
        link.metadata = metadata

        transaction.on_commit(
            lambda: _record_state_change(
                workspace, current, rule.to_state, actor, current_instance, rule, trigger, locked_link
            )
        )
    return rule
