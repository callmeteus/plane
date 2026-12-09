# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work item data the engine reads: a snapshot for conditions and activity diffs, keys, URLs and smart values."""

# Python imports
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.conf import settings
from django.utils import timezone

# Module imports
from plane.db.models import CycleIssue, IssueAssignee, IssueLabel, ModuleIssue, User


def workspace_timezone(workspace):
    try:
        return ZoneInfo(getattr(workspace, "timezone", None) or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def local_today(workspace, now=None):
    """Today's date in the workspace's timezone."""
    return (now or timezone.now()).astimezone(workspace_timezone(workspace)).date()


def work_item_key(issue):
    return f"{issue.project.identifier}-{issue.sequence_id}"


def web_base_url():
    return (settings.WEB_URL or settings.APP_BASE_URL or "").rstrip("/")


def work_item_url(issue):
    base = web_base_url()
    if not base:
        return ""
    return f"{base}/{issue.workspace.slug}/browse/{work_item_key(issue)}/"


def snapshot(issue):
    """The work item's current values, shaped like ``IssueDetailSerializer`` output for the fields the activity
    trackers and outgoing webhooks diff (``current_instance``) and the conditions read."""
    cycle_issue = CycleIssue.objects.filter(issue_id=issue.id).order_by("-created_at").first()
    return {
        "id": str(issue.id),
        "name": issue.name,
        "state_id": str(issue.state_id) if issue.state_id else None,
        "priority": issue.priority,
        "start_date": issue.start_date.isoformat() if issue.start_date else None,
        "target_date": issue.target_date.isoformat() if issue.target_date else None,
        "parent_id": str(issue.parent_id) if issue.parent_id else None,
        "estimate_point": str(issue.estimate_point_id) if issue.estimate_point_id else None,
        "description_html": issue.description_html,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "created_by": str(issue.created_by_id) if issue.created_by_id else None,
        "assignee_ids": sorted(
            str(i) for i in IssueAssignee.objects.filter(issue_id=issue.id).values_list("assignee_id", flat=True)
        ),
        "label_ids": sorted(
            str(i) for i in IssueLabel.objects.filter(issue_id=issue.id).values_list("label_id", flat=True)
        ),
        "module_ids": sorted(
            str(i)
            for i in ModuleIssue.objects.filter(issue_id=issue.id, module__archived_at__isnull=True).values_list(
                "module_id", flat=True
            )
        ),
        "cycle_id": str(cycle_issue.cycle_id) if cycle_issue else None,
    }


def display_name(user):
    if user is None:
        return ""
    return user.display_name or " ".join(filter(None, [user.first_name, user.last_name])) or ""


def smart_values(issue, item, rule, event, event_actor, today):
    """Values of the ``{{...}}`` placeholders listed in ``registry.SMART_VALUES``."""
    assignees = User.objects.filter(id__in=item["assignee_ids"]).order_by("display_name")
    github = event.get("github") or {}
    return {
        "work_item.key": work_item_key(issue),
        "work_item.title": issue.name,
        "work_item.url": work_item_url(issue),
        "work_item.state": issue.state.name if issue.state_id else "",
        "work_item.priority": issue.priority,
        "work_item.assignees": ", ".join(display_name(user) for user in assignees),
        "project.name": issue.project.name,
        "actor.name": display_name(event_actor) if event_actor else "Automation",
        "rule.name": rule.name,
        "event.url": event.get("url") or "",
        "event.title": github.get("title") or event.get("summary") or "",
        "event.branch": github.get("branch") or "",
        "today": today.isoformat(),
    }


def parse_date(value):
    if not value:
        return None
    if hasattr(value, "isoformat") and not isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value)).date()
    except ValueError:
        return None
