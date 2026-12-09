# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What rules do. One handler per action type in ``registry.ACTIONS``.

Work item changes go through the same path as the app (``IssueCreateSerializer`` + ``issue_activity`` +
``model_activity``, queued after commit), so activity, notifications, ``completed_at`` and outgoing webhooks
behave as if a user made them. Every activity task gets the ``automation`` marker (rule, event URL and the depth
of the change), which the activity task stores on the activity and passes on to the events it emits.

A handler returns a success message, raises :class:`ActionSkipped` when there is nothing to do (already in the
state, id not in this project, ...) and raises anything else on failure. :class:`FatalActionError` stops the
remaining actions.
"""

# Python imports
import hashlib
import hmac
import json
import logging
from datetime import date, timedelta

# Django imports
from django.conf import settings
from django.core import serializers as django_serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

# Third party imports
import requests
from crum import impersonate

# Module imports
from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    IssueComment,
    IssueSubscriber,
    Label,
    Module,
    ModuleIssue,
    Notification,
    ProjectMember,
    State,
)
from plane.utils.automation import registry as R
from plane.utils.automation.items import (
    display_name,
    snapshot,
    work_item_key,
    work_item_url,
)
from plane.utils.automation.templating import render, to_html
from plane.utils.url_security import pinned_fetch

logger = logging.getLogger("plane.worker")

WEBHOOK_TIMEOUT_SECONDS = 10
WEBHOOK_SIGNATURE_HEADER = "X-Plane-Automation-Signature"
MAX_NOTIFICATION_RECEIVERS = 200


class ActionSkipped(Exception):
    pass


class FatalActionError(Exception):
    pass


class ActionContext:
    def __init__(self, rule, issue, event, actor, event_actor, today, smart_values, origin_url):
        self.rule = rule
        self.issue = issue
        self.event = event
        self.actor = actor
        self.event_actor = event_actor
        self.today = today
        self.smart_values = smart_values
        self.origin_url = origin_url
        self.depth = int(event.get("depth") or 0)

    @property
    def marker(self):
        """``issue_activity(automation=...)``: stored on the activity, and the events those activities emit
        carry ``origin="automation"`` with ``depth + 1``."""
        return {
            "rule_id": str(self.rule.id),
            "rule_name": self.rule.name,
            "url": self.event.get("url") or None,
            "depth": self.depth + 1,
        }

    def refresh(self):
        current = Issue.issue_objects.filter(pk=self.issue.pk).select_related("project", "workspace", "state").first()
        if current is None:
            raise FatalActionError("The work item no longer exists.")
        self.issue = current
        return current


# --------------------------------------------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------------------------------------------


def _queue_issue_activity(ctx, **kwargs):
    from plane.bgtasks.issue_activities_task import issue_activity

    marker = ctx.marker
    actor_id = str(ctx.actor.id)
    origin = ctx.origin_url
    epoch = int(timezone.now().timestamp())
    transaction.on_commit(
        lambda: issue_activity.delay(
            actor_id=actor_id, epoch=epoch, notification=True, origin=origin, automation=marker, **kwargs
        )
    )


def _queue_model_activity(ctx, **kwargs):
    from plane.bgtasks.webhook_task import model_activity

    actor_id = str(ctx.actor.id)
    origin = ctx.origin_url
    slug = ctx.issue.workspace.slug
    transaction.on_commit(lambda: model_activity.delay(actor_id=actor_id, slug=slug, origin=origin, **kwargs))


def update_issue(ctx, issue, data):
    """Change ``issue`` like ``IssueViewSet.partial_update`` does (serializer + activity + model activity)."""
    from plane.app.serializers import IssueCreateSerializer

    current_instance = json.dumps(snapshot(issue), cls=DjangoJSONEncoder)
    serializer = IssueCreateSerializer(issue, data=data, partial=True, context={"project_id": issue.project_id})
    serializer.is_valid(raise_exception=True)
    # BaseModel.save() takes updated_by from the current user; there is none in the worker
    with impersonate(ctx.actor):
        serializer.save()
    _queue_issue_activity(
        ctx,
        type="issue.activity.updated",
        requested_data=json.dumps(data, cls=DjangoJSONEncoder),
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        current_instance=current_instance,
    )
    _queue_model_activity(
        ctx,
        model_name="issue",
        model_id=str(issue.id),
        requested_data=data,
        current_instance=current_instance,
    )


def resolve_state(project_id, config):
    """The target state in ``project_id`` for ``{"state_id"}`` or ``{"state_group"}``, or None."""
    if config.get("state_id"):
        return State.objects.filter(pk=config["state_id"], project_id=project_id).first()
    group = config.get("state_group")
    if group:
        return State.objects.filter(project_id=project_id, group=group).order_by("-default", "sequence").first()
    return None


def _state_skip_message(config):
    if config.get("state_group"):
        return f"This project has no state in the {config['state_group']} group."
    return "The state does not belong to this work item's project."


def _editors(project_id, user_ids):
    """Users that can be assigned in the project (active members with role Member or Admin)."""
    return {
        str(i)
        for i in ProjectMember.objects.filter(
            project_id=project_id,
            member_id__in=list(user_ids),
            is_active=True,
            role__gte=15,
            member__is_bot=False,
            member__is_active=True,
        ).values_list("member_id", flat=True)
    }


def _set_list(ctx, key, new_ids, current_ids):
    if set(new_ids) == set(current_ids):
        raise ActionSkipped("Nothing to change.")
    update_issue(ctx, ctx.issue, {key: sorted(new_ids)})


# --------------------------------------------------------------------------------------------------------------
# Handlers
# --------------------------------------------------------------------------------------------------------------


def set_state(ctx, config):
    issue = ctx.issue
    state = resolve_state(issue.project_id, config)
    if state is None:
        raise ActionSkipped(_state_skip_message(config))
    if issue.state_id == state.id:
        raise ActionSkipped(f"Already in {state.name}.")
    update_issue(ctx, issue, {"state_id": str(state.id)})
    return f"State set to {state.name}."


def set_priority(ctx, config):
    priority = config.get("priority")
    if ctx.issue.priority == priority:
        raise ActionSkipped(f"Priority is already {priority}.")
    update_issue(ctx, ctx.issue, {"priority": priority})
    return f"Priority set to {priority}."


def assign(ctx, config):
    issue = ctx.issue
    current = set(snapshot(issue)["assignee_ids"])
    wanted = [str(i) for i in config.get("user_ids") or []]
    include = config.get("include") or []
    if "creator" in include and issue.created_by_id:
        wanted.append(str(issue.created_by_id))
    if "actor" in include and ctx.event_actor is not None:
        wanted.append(str(ctx.event_actor.id))
    valid = _editors(issue.project_id, wanted)
    if wanted and not valid:
        raise ActionSkipped("None of the users can be assigned in this project.")
    new = current | valid if config.get("mode", "add") == "add" else valid
    _set_list(ctx, "assignee_ids", new, current)
    ignored = len(set(wanted) - valid)
    return f"Assignees updated ({len(new)})." + (f" {ignored} user(s) can't be assigned here." if ignored else "")


def unassign(ctx, config):
    current = set(snapshot(ctx.issue)["assignee_ids"])
    new = set() if config.get("all") else current - {str(i) for i in config.get("user_ids") or []}
    _set_list(ctx, "assignee_ids", new, current)
    return f"Assignees updated ({len(new)})."


def _project_labels(project_id, label_ids):
    return {
        str(i)
        for i in Label.objects.filter(project_id=project_id, pk__in=list(label_ids or [])).values_list("id", flat=True)
    }


def add_labels(ctx, config):
    current = set(snapshot(ctx.issue)["label_ids"])
    valid = _project_labels(ctx.issue.project_id, config.get("label_ids"))
    if not valid:
        raise ActionSkipped("None of the labels belong to this work item's project.")
    _set_list(ctx, "label_ids", current | valid, current)
    return f"Added {len(valid - current)} label(s)."


def remove_labels(ctx, config):
    current = set(snapshot(ctx.issue)["label_ids"])
    removed = {str(i) for i in config.get("label_ids") or []}
    _set_list(ctx, "label_ids", current - removed, current)
    return f"Removed {len(current & removed)} label(s)."


def set_date(ctx, config):
    issue = ctx.issue
    field = config.get("field")
    mode = config.get("mode")
    if mode == "clear":
        value = None
    elif mode == "absolute":
        value = date.fromisoformat(config["date"])
    else:
        value = ctx.today + timedelta(days=int(config.get("days") or 0))
    if getattr(issue, field) == value:
        raise ActionSkipped("Nothing to change.")
    start = value if field == "start_date" else issue.start_date
    target = value if field == "target_date" else issue.target_date
    if start and target and start > target:
        raise ValueError("The start date can't be after the due date.")
    update_issue(ctx, issue, {field: value.isoformat() if value else None})
    return f"{field} set to {value.isoformat() if value else 'empty'}."


def add_to_cycle(ctx, config):
    issue = ctx.issue
    now = timezone.now()
    cycles = Cycle.objects.filter(project_id=issue.project_id, archived_at__isnull=True)
    if config.get("cycle_id") == R.ACTIVE_CYCLE:
        cycle = cycles.filter(start_date__lte=now, end_date__gte=now).order_by("start_date").first()
        if cycle is None:
            raise ActionSkipped("The project has no active cycle.")
    else:
        cycle = cycles.filter(pk=config.get("cycle_id")).first()
        if cycle is None:
            raise ActionSkipped("The cycle does not belong to this work item's project.")
    if cycle.end_date is not None and cycle.end_date < now:
        raise ActionSkipped(f"{cycle.name} is already completed.")

    existing = CycleIssue.objects.filter(issue_id=issue.id, project_id=issue.project_id).first()
    if existing is not None and existing.cycle_id == cycle.id:
        raise ActionSkipped(f"Already in {cycle.name}.")
    updated, created = [], []
    if existing is not None:
        updated.append(
            {"old_cycle_id": str(existing.cycle_id), "new_cycle_id": str(cycle.id), "issue_id": str(issue.id)}
        )
        CycleIssue.objects.filter(pk=existing.pk).update(cycle_id=cycle.id, updated_by=ctx.actor, updated_at=now)
    else:
        created = CycleIssue.objects.bulk_create(
            [
                CycleIssue(
                    project_id=issue.project_id,
                    workspace_id=issue.workspace_id,
                    created_by_id=ctx.actor.id,
                    updated_by_id=ctx.actor.id,
                    cycle_id=cycle.id,
                    issue_id=issue.id,
                )
            ]
        )
    _queue_issue_activity(
        ctx,
        type="cycle.activity.created",
        requested_data=json.dumps({"cycles_list": [str(issue.id)]}),
        issue_id=None,
        project_id=str(issue.project_id),
        current_instance=json.dumps(
            {
                "updated_cycle_issues": updated,
                "created_cycle_issues": django_serializers.serialize("json", created),
            }
        ),
    )
    return f"Added to {cycle.name}."


def add_to_module(ctx, config):
    issue = ctx.issue
    modules = list(
        Module.objects.filter(
            project_id=issue.project_id, pk__in=list(config.get("module_ids") or []), archived_at__isnull=True
        ).values_list("id", "name")
    )
    if not modules:
        raise ActionSkipped("None of the modules belong to this work item's project.")
    existing = set(ModuleIssue.objects.filter(issue_id=issue.id).values_list("module_id", flat=True))
    new = [(module_id, name) for module_id, name in modules if module_id not in existing]
    if not new:
        raise ActionSkipped("Already in the modules.")
    ModuleIssue.objects.bulk_create(
        [
            ModuleIssue(
                issue_id=issue.id,
                module_id=module_id,
                project_id=issue.project_id,
                workspace_id=issue.workspace_id,
                created_by_id=ctx.actor.id,
                updated_by_id=ctx.actor.id,
            )
            for module_id, _ in new
        ],
        ignore_conflicts=True,
    )
    for module_id, _ in new:
        _queue_issue_activity(
            ctx,
            type="module.activity.created",
            requested_data=json.dumps({"module_id": str(module_id)}),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=None,
        )
    return "Added to " + ", ".join(name for _, name in new) + "."


def add_comment(ctx, config):
    from plane.app.serializers import IssueCommentSerializer

    issue = ctx.issue
    body = render(config.get("body"), ctx.smart_values).strip()
    if not body:
        raise ActionSkipped("The comment is empty.")
    comment = IssueComment(
        issue_id=issue.id,
        project_id=issue.project_id,
        workspace_id=issue.workspace_id,
        comment_html=to_html(body),
        actor=ctx.actor,
    )
    with impersonate(ctx.actor):
        comment.save()
    data = IssueCommentSerializer(comment).data
    _queue_issue_activity(
        ctx,
        type="comment.activity.created",
        requested_data=json.dumps(data, cls=DjangoJSONEncoder),
        issue_id=str(issue.id),
        project_id=str(issue.project_id),
        current_instance=None,
    )
    _queue_model_activity(
        ctx,
        model_name="issue_comment",
        model_id=str(comment.id),
        requested_data={"comment_html": comment.comment_html},
        current_instance=None,
    )
    return "Comment added."


def create_sub_work_item(ctx, config):
    from plane.app.serializers import IssueCreateSerializer

    issue = ctx.issue
    title = render(config.get("title"), ctx.smart_values).strip()[:255]
    if not title:
        raise ActionSkipped("The title is empty.")
    data = {"name": title, "parent_id": str(issue.id)}
    notes = []
    if config.get("state_id"):
        state = State.objects.filter(pk=config["state_id"], project_id=issue.project_id).first()
        if state is not None:
            data["state_id"] = str(state.id)
        else:
            notes.append("the state is not in this project, the default state was used")
    if config.get("priority"):
        data["priority"] = config["priority"]
    assignees = _editors(issue.project_id, config.get("assignee_ids") or [])
    if assignees:
        data["assignee_ids"] = sorted(assignees)
    serializer = IssueCreateSerializer(
        data=data,
        context={
            "project_id": issue.project_id,
            "workspace_id": issue.workspace_id,
            "default_assignee_id": issue.project.default_assignee_id,
        },
    )
    serializer.is_valid(raise_exception=True)
    with impersonate(ctx.actor):
        child = serializer.save()
    _queue_issue_activity(
        ctx,
        type="issue.activity.created",
        requested_data=json.dumps(data, cls=DjangoJSONEncoder),
        issue_id=str(child.id),
        project_id=str(issue.project_id),
        current_instance=None,
    )
    _queue_model_activity(ctx, model_name="issue", model_id=str(child.id), requested_data=data, current_instance=None)
    message = f"Created {issue.project.identifier}-{child.sequence_id}."
    return message + (f" Note: {'; '.join(notes)}." if notes else "")


def set_parent_state(ctx, config):
    parent = (
        Issue.issue_objects.filter(pk=ctx.issue.parent_id).select_related("project", "workspace").first()
        if ctx.issue.parent_id
        else None
    )
    if parent is None:
        raise ActionSkipped("The work item has no parent.")
    state = resolve_state(parent.project_id, config)
    if state is None:
        raise ActionSkipped(_state_skip_message(config))
    if parent.state_id == state.id:
        raise ActionSkipped(f"The parent is already in {state.name}.")
    update_issue(ctx, parent, {"state_id": str(state.id)})
    return f"Parent {work_item_key(parent)} set to {state.name}."


def notify(ctx, config):
    issue = ctx.issue
    receivers = {str(i) for i in config.get("user_ids") or []}
    recipients = config.get("recipients") or []
    if "assignees" in recipients:
        receivers |= set(snapshot(issue)["assignee_ids"])
    if "creator" in recipients and issue.created_by_id:
        receivers.add(str(issue.created_by_id))
    if "subscribers" in recipients:
        receivers |= {
            str(i) for i in IssueSubscriber.objects.filter(issue_id=issue.id).values_list("subscriber_id", flat=True)
        }
    # only people who can see the work item
    allowed = {
        str(i)
        for i in ProjectMember.objects.filter(
            project_id=issue.project_id,
            member_id__in=list(receivers),
            is_active=True,
            member__is_bot=False,
            member__is_active=True,
        ).values_list("member_id", flat=True)
    }
    if not allowed:
        raise ActionSkipped("No one to notify.")
    message = render(config.get("message"), ctx.smart_values).strip()
    data = {
        "issue": {
            "id": str(issue.id),
            "name": issue.name,
            "identifier": issue.project.identifier,
            "sequence_id": issue.sequence_id,
            "state_name": issue.state.name if issue.state_id else "",
            "state_group": issue.state.group if issue.state_id else "",
        },
        "issue_activity": {
            "id": None,
            "verb": "notified",
            "field": "automation",
            "actor": str(ctx.actor.id),
            "new_value": message,
            "old_value": "",
            "old_identifier": None,
            "new_identifier": None,
        },
        "automation": {"rule_id": str(ctx.rule.id), "rule_name": ctx.rule.name, "url": ctx.event.get("url") or None},
    }
    Notification.objects.bulk_create(
        [
            Notification(
                workspace_id=issue.workspace_id,
                project_id=issue.project_id,
                sender="in_app:automation",
                triggered_by_id=ctx.actor.id,
                receiver_id=receiver,
                entity_identifier=issue.id,
                entity_name="issue",
                title=message[:1000],
                message_html=to_html(message),
                message_stripped=message,
                data=data,
            )
            for receiver in sorted(allowed)[:MAX_NOTIFICATION_RECEIVERS]
        ]
    )
    return f"Notified {len(allowed)} user(s)."


def webhook_payload(ctx, include_work_item):
    issue = ctx.issue
    event = ctx.event
    payload = {
        "rule": {"id": str(ctx.rule.id), "name": ctx.rule.name, "scope": ctx.rule.scope},
        "event": {
            "trigger": event.get("trigger"),
            "summary": event.get("summary") or "",
            "url": event.get("url") or None,
            "origin": event.get("origin"),
            "actor": {"id": str(ctx.event_actor.id), "display_name": display_name(ctx.event_actor)}
            if ctx.event_actor
            else None,
        },
        "workspace": {"id": str(issue.workspace_id), "slug": issue.workspace.slug},
        "sent_at": timezone.now().isoformat(),
    }
    if include_work_item:
        item = snapshot(issue)
        item.pop("description_html", None)
        payload["work_item"] = {
            **item,
            "key": work_item_key(issue),
            "url": work_item_url(issue),
            "state": {"id": item["state_id"], "name": issue.state.name, "group": issue.state.group}
            if issue.state_id
            else None,
        }
    return payload


def send_webhook(ctx, config):
    body = json.dumps(webhook_payload(ctx, config.get("include_work_item", True)), cls=DjangoJSONEncoder).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "Plane-Automation"}
    secret = config.get("secret") or ""
    if secret:
        headers[WEBHOOK_SIGNATURE_HEADER] = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    try:
        response = pinned_fetch(
            "POST",
            config.get("url"),
            allowed_ips=settings.WEBHOOK_ALLOWED_IPS,
            allowed_hosts=settings.WEBHOOK_ALLOWED_HOSTS,
            headers=headers,
            data=body,
            timeout=WEBHOOK_TIMEOUT_SECONDS,
        )
    except ValueError:
        raise ValueError("The webhook URL is not allowed.")
    except requests.RequestException as e:
        raise ValueError(f"The webhook request failed ({type(e).__name__}).")
    status_code = response.status_code
    response.close()
    if status_code >= 400:
        raise ValueError(f"The webhook answered HTTP {status_code}.")
    return f"HTTP {status_code}"


HANDLERS = {
    R.A_SET_STATE: set_state,
    R.A_SET_PRIORITY: set_priority,
    R.A_ASSIGN: assign,
    R.A_UNASSIGN: unassign,
    R.A_ADD_LABELS: add_labels,
    R.A_REMOVE_LABELS: remove_labels,
    R.A_SET_DATE: set_date,
    R.A_ADD_TO_CYCLE: add_to_cycle,
    R.A_ADD_TO_MODULE: add_to_module,
    R.A_ADD_COMMENT: add_comment,
    R.A_CREATE_SUB_WORK_ITEM: create_sub_work_item,
    R.A_SET_PARENT_STATE: set_parent_state,
    R.A_NOTIFY: notify,
    R.A_SEND_WEBHOOK: send_webhook,
}

assert set(HANDLERS) == set(R.ACTIONS), "every action in the registry needs a handler"
