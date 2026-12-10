# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Turn what happened to a work item into automation events and queue them.

Work item events are not emitted by the views: ``plane.bgtasks.issue_activities_task.issue_activity`` (which every
create / update / comment / cycle / module path already calls, with the activities it computed) calls
:func:`emit_activity_events` after saving the activities. The mapping:

- ``issue.activity.created`` → ``work_item_created``
- ``issue.activity.updated`` → ``work_item_updated`` when one of ``registry.WORK_ITEM_FIELDS`` changed, plus
  ``state_changed`` when the state changed (the engine then checks ``sub_work_items_completed`` on the parent)
- ``cycle.activity.*`` / ``module.activity.*`` → ``work_item_updated`` (``cycle`` / ``module``), per work item
- ``comment.activity.created`` → ``comment_created``

GitHub development events come from ``plane.utils.github_events.on_development_event`` (:func:`emit_github_event`).

Events caused by an automation carry ``origin="automation"``, the causing rule and ``depth`` (the marker's depth),
which the engine uses for loop protection. Changes imported by a plugin carry ``origin="integration"`` (depth 0,
the actor is the plugin's bot user, ``integration`` = ``{"plugin_id", "plugin_name", "url"}``): rules react to them
like to a user's change (there is no loop: imports never come from Plane changes).
"""

# Python imports
import logging
from collections import OrderedDict

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import IssueDevelopmentLink
from plane.utils.automation import registry as R
from plane.utils.automation.conditions import ORIGIN_AUTOMATION, ORIGIN_INTEGRATION, ORIGIN_USER

logger = logging.getLogger("plane.worker")

# IssueActivity.field -> work_item_updated field
ACTIVITY_FIELDS = {
    "state": "state",
    "priority": "priority",
    "assignees": "assignees",
    "labels": "labels",
    "start_date": "start_date",
    "target_date": "target_date",
    "cycles": "cycle",
    "modules": "module",
    "parent": "parent",
    "name": "name",
    "description": "description",
}
LIST_FIELDS = {"assignees", "labels", "cycle", "module"}


def _work_item_field(activity_field):
    if not activity_field:
        return None
    if activity_field.startswith("estimate_"):
        return "estimate"
    return ACTIVITY_FIELDS.get(activity_field)


def _str(value):
    return str(value) if value is not None else None


def _changes(activities):
    """``{field: {"old", "new"}}`` (ids for state; ``added`` / ``removed`` ids for list fields)."""
    changes = OrderedDict()
    for activity in activities:
        field = _work_item_field(activity.field)
        if field is None:
            continue
        if field in LIST_FIELDS:
            change = changes.setdefault(field, {"added": [], "removed": []})
            if activity.new_identifier:
                change["added"].append(str(activity.new_identifier))
            if activity.old_identifier and activity.verb != "created":
                change["removed"].append(str(activity.old_identifier))
        elif field == "state":
            changes[field] = {"old": _str(activity.old_identifier), "new": _str(activity.new_identifier)}
        elif field in ("description",):
            changes[field] = {}
        else:
            changes[field] = {"old": activity.old_value, "new": activity.new_value}
    return changes


def _base_event(workspace_id, project_id, issue_id, actor_id, automation, integration=None):
    automation = automation if isinstance(automation, dict) else None
    integration = integration if isinstance(integration, dict) and not automation else None
    event = {
        "workspace_id": str(workspace_id),
        "project_id": str(project_id),
        "issue_id": str(issue_id),
        "actor_id": _str(actor_id),
        "origin": ORIGIN_AUTOMATION if automation else (ORIGIN_INTEGRATION if integration else ORIGIN_USER),
        "depth": int(automation.get("depth") or 1) if automation else 0,
        "rule_id": _str(automation.get("rule_id")) if automation else None,
        "github": None,
        "url": None,
    }
    if integration:
        event["integration"] = {
            "plugin_id": integration.get("plugin_id"),
            "plugin_name": integration.get("plugin_name"),
            "url": integration.get("url"),
        }
        event["url"] = integration.get("url") or None
    return event


def build_activity_events(
    activity_type, issue_id, project_id, workspace_id, actor_id, activities, automation=None, integration=None
):
    """The events for one ``issue_activity`` call (see the module docstring)."""
    events = []
    if activity_type == "issue.activity.created" and issue_id:
        event = _base_event(workspace_id, project_id, issue_id, actor_id, automation, integration)
        events.append({**event, "triggers": [R.T_WORK_ITEM_CREATED], "changes": {}, "summary": "Work item created"})
    elif activity_type == "comment.activity.created" and issue_id:
        comment_id = next((a.issue_comment_id for a in activities if a.field == "comment"), None)
        event = _base_event(workspace_id, project_id, issue_id, actor_id, automation, integration)
        events.append(
            {
                **event,
                "triggers": [R.T_COMMENT_CREATED],
                "changes": {},
                "comment_id": _str(comment_id),
                "summary": "Comment added",
            }
        )
    elif activity_type in (
        "issue.activity.updated",
        "cycle.activity.created",
        "cycle.activity.deleted",
        "module.activity.created",
        "module.activity.deleted",
    ):
        by_issue = OrderedDict()
        for activity in activities:
            if activity.issue_id:
                by_issue.setdefault(str(activity.issue_id), []).append(activity)
        for item_id, item_activities in by_issue.items():
            changes = _changes(item_activities)
            if not changes:
                continue
            triggers = [R.T_WORK_ITEM_UPDATED]
            if "state" in changes:
                triggers.append(R.T_STATE_CHANGED)
            event = _base_event(workspace_id, project_id, item_id, actor_id, automation, integration)
            events.append(
                {
                    **event,
                    "triggers": triggers,
                    "changes": dict(changes),
                    "summary": "Updated: " + ", ".join(changes.keys()),
                }
            )
    return events


def _queue(events, project_id, workspace_id):
    from plane.bgtasks.automation_task import automation_dispatch
    from plane.utils.automation.engine import has_rules

    for event in events:
        triggers = list(event["triggers"])
        if R.T_STATE_CHANGED in triggers:
            triggers.append(R.T_SUB_WORK_ITEMS_COMPLETED)
        if has_rules(workspace_id, project_id, triggers):
            transaction.on_commit(lambda event=event: automation_dispatch.delay(event))


def emit_activity_events(
    activity_type, issue_id, project_id, workspace_id, actor_id, activities, automation=None, integration=None
):
    """Queue the automation events of an ``issue_activity`` call. Never raises."""
    try:
        events = build_activity_events(
            activity_type, issue_id, project_id, workspace_id, actor_id, activities, automation, integration
        )
        _queue(events, project_id, workspace_id)
    except Exception:
        logger.exception("Automation event emission failed", extra={"type": activity_type})


# --------------------------------------------------------------------------------------------------------------
# GitHub
# --------------------------------------------------------------------------------------------------------------

PULL_REQUEST_TRIGGERS = {
    "converted_to_draft": R.T_GITHUB_PULL_REQUEST_DRAFT,
    "ready_for_review": R.T_GITHUB_PULL_REQUEST_READY_FOR_REVIEW,
    "merged": R.T_GITHUB_PULL_REQUEST_MERGED,
    "closed": R.T_GITHUB_PULL_REQUEST_CLOSED,
    "reopened": R.T_GITHUB_PULL_REQUEST_REOPENED,
}

GITHUB_SUMMARIES = {
    R.T_GITHUB_BRANCH_CREATED: "Branch created",
    R.T_GITHUB_COMMIT_PUSHED: "Commit pushed",
    R.T_GITHUB_PULL_REQUEST_OPENED: "Pull request opened",
    R.T_GITHUB_PULL_REQUEST_DRAFT: "Draft pull request",
    R.T_GITHUB_PULL_REQUEST_READY_FOR_REVIEW: "Pull request ready for review",
    R.T_GITHUB_PULL_REQUEST_MERGED: "Pull request merged",
    R.T_GITHUB_PULL_REQUEST_CLOSED: "Pull request closed",
    R.T_GITHUB_PULL_REQUEST_REOPENED: "Pull request reopened",
}


def github_trigger_for(kind, action, link_state=""):
    """The trigger of a development event, or None (pull request ``edited`` / ``synchronize``, branch ``pushed``
    / ``deleted``). A pull request opened as a draft fires ``github_pull_request_draft``, not ``..._opened``."""
    if kind == IssueDevelopmentLink.KIND_BRANCH:
        return R.T_GITHUB_BRANCH_CREATED if action == "created" else None
    if kind == IssueDevelopmentLink.KIND_COMMIT:
        return R.T_GITHUB_COMMIT_PUSHED if action == "pushed" else None
    if kind == IssueDevelopmentLink.KIND_PULL_REQUEST:
        if action == "opened":
            if link_state == IssueDevelopmentLink.STATE_DRAFT:
                return R.T_GITHUB_PULL_REQUEST_DRAFT
            return R.T_GITHUB_PULL_REQUEST_OPENED
        return PULL_REQUEST_TRIGGERS.get(action)
    return None


def _safe_url(url):
    return url if isinstance(url, str) and url.startswith("https://") and len(url) <= 1000 else None


def build_github_event(workspace, issue, kind, action, link):
    trigger_type = github_trigger_for(kind, action, link.state)
    if trigger_type is None:
        return None
    from plane.utils.automation.actors import github_author_user_id

    metadata = link.metadata or {}
    if kind == IssueDevelopmentLink.KIND_BRANCH:
        branch = link.external_id
    elif kind == IssueDevelopmentLink.KIND_COMMIT:
        branch = metadata.get("branch") or ""
    else:
        branch = metadata.get("head_ref") or ""
    reference = link.repository_full_name
    if kind == IssueDevelopmentLink.KIND_PULL_REQUEST:
        reference = f"{link.repository_full_name}#{link.external_id}"
    elif kind == IssueDevelopmentLink.KIND_COMMIT:
        reference = f"{link.repository_full_name}@{link.external_id[:7]}"
    elif kind == IssueDevelopmentLink.KIND_BRANCH:
        reference = f"{link.repository_full_name}:{link.external_id}"
    return {
        "workspace_id": str(workspace.id),
        "project_id": str(issue.project_id),
        "issue_id": str(issue.id),
        "triggers": [trigger_type],
        "changes": {},
        "actor_id": github_author_user_id(link, issue.project_id),
        "origin": ORIGIN_USER,
        "depth": 0,
        "rule_id": None,
        "github": {
            "kind": kind,
            "action": action,
            "repository": link.repository_full_name,
            "title": link.title,
            "branch": branch,
            "base_branch": (metadata.get("base_ref") or "") if kind == IssueDevelopmentLink.KIND_PULL_REQUEST else "",
            "link_id": str(link.id),
        },
        "url": _safe_url(link.url),
        "summary": f"{GITHUB_SUMMARIES[trigger_type]}: {reference} {link.title}".strip()[:300],
    }


def emit_github_event(workspace, issue, kind, action, link):
    event = build_github_event(workspace, issue, kind, action, link)
    if event is None:
        return None
    _queue([event], issue.project_id, workspace.id)
    return event
