# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Run the automation rules of an event.

An event is a compact dict (see ``plane.utils.automation.events``)::

    {"workspace_id", "project_id", "issue_id", "triggers": [...], "changes": {...}, "actor_id",
     "origin": "user" | "automation" | "system", "depth": 0, "rule_id": <rule that caused it> | None,
     "github": {...} | None, "summary": "...", "url": ... | None,
     # manual runs only
     "target_rule_id", "run_id"}

For every trigger of the event, ALL enabled rules with that trigger that apply to the work item run (unlike the
old GitHub-only automations, where only the first match ran): the rules of the item's project first, then the
workspace rules whose ``project_ids`` is empty or contains the project, each group by ``sort_order``. Rules see
the work item as the previous rules left it.

Per rule:

1. the trigger configuration must match (state from / to, fields, repositories); otherwise nothing is logged;
2. loop protection: events caused by an automation (``origin="automation"``) are skipped unless the rule allows
   automation triggers, and events ``MAX_DEPTH`` (5) automation hops deep are always skipped. Both are logged
   with status ``skipped``;
3. GitHub triggers run at most once per development link, rule and trigger (recorded in the link metadata, under a
   row lock), so a re-delivered webhook does nothing;
4. conditions (``all`` / ``any``) must match, else the run is logged as ``no_match``;
5. the actions run in order, each in its own savepoint. One failing action makes the run ``partial`` and the
   others still run, unless it is fatal (the work item disappeared); all failing makes it ``error``;
6. an ``AutomationRun`` is written and the rule's ``last_run_at`` / ``last_run_status`` / ``run_count`` are
   updated.
"""

# Python imports
import logging
import time
import uuid

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import F, Q

# Module imports
from plane.db.models import AutomationRule, AutomationRun, Issue, IssueDevelopmentLink, User
from plane.utils.automation import registry as R
from plane.utils.automation.actions import HANDLERS, ActionContext, ActionSkipped, FatalActionError
from plane.utils.automation.actors import resolve_run_as
from plane.utils.automation.conditions import (
    ORIGIN_AUTOMATION,
    ConditionContext,
    matches,
    trigger_matches,
)
from plane.utils.automation.items import local_today, smart_values, snapshot, web_base_url

logger = logging.getLogger("plane.worker")

# IssueDevelopmentLink.metadata key: {trigger: [rule ids that ran for this link]}
GITHUB_APPLIED_METADATA_KEY = "automations"
MAX_MESSAGE_LENGTH = 500


def rules_for(workspace_id, project_id, trigger_type, rule_id=None):
    """Enabled rules with the trigger that apply to the project: project rules, then workspace rules."""
    base = AutomationRule.objects.filter(workspace_id=workspace_id, trigger_type=trigger_type, is_enabled=True)
    if rule_id:
        base = base.filter(pk=rule_id)
    project_rules = list(
        base.filter(scope=AutomationRule.SCOPE_PROJECT, project_id=project_id).order_by("sort_order", "created_at")
    )
    workspace_rules = list(
        base.filter(scope=AutomationRule.SCOPE_WORKSPACE)
        .filter(Q(project_ids=[]) | Q(project_ids__contains=[str(project_id)]))
        .order_by("sort_order", "created_at")
    )
    return project_rules + workspace_rules


def has_rules(workspace_id, project_id, trigger_types):
    """Cheap check before queueing an event: is there any enabled rule for these triggers?"""
    return (
        AutomationRule.objects.filter(workspace_id=workspace_id, trigger_type__in=list(trigger_types), is_enabled=True)
        .filter(Q(scope=AutomationRule.SCOPE_WORKSPACE) | Q(project_id=project_id))
        .exists()
    )


def load_issue(issue_id, project_id=None):
    queryset = Issue.issue_objects.filter(pk=issue_id).select_related("project", "workspace", "state")
    if project_id:
        queryset = queryset.filter(project_id=project_id)
    return queryset.first()


def _short(message):
    message = str(message or "")
    return message if len(message) <= MAX_MESSAGE_LENGTH else message[: MAX_MESSAGE_LENGTH - 1] + "…"


def _error_message(error):
    detail = getattr(error, "detail", None)
    if detail is not None:
        return _short(f"Invalid change: {detail}")
    return _short(str(error) or type(error).__name__)


def record_run(
    rule, issue, event, trigger_type, status, actions=None, error=None, started=None, run_id=None, dedupe_key=None
):
    duration_ms = int((time.monotonic() - started) * 1000) if started else 0
    try:
        # savepoint: a duplicate dedupe_key must not break the surrounding transaction
        with transaction.atomic():
            run = AutomationRun.objects.create(
                id=run_id or uuid.uuid4(),
                rule=rule,
                workspace_id=rule.workspace_id,
                issue=issue,
                trigger_type=trigger_type,
                status=status,
                actions=actions or [],
                error=_short(error) if error else None,
                depth=int(event.get("depth") or 0),
                duration_ms=max(duration_ms, 0),
                event={"summary": _short(event.get("summary") or ""), "url": event.get("url") or None},
                dedupe_key=dedupe_key,
            )
    except IntegrityError:
        logger.info("Automation run already recorded", extra={"rule_id": str(rule.id), "dedupe_key": dedupe_key})
        return None
    AutomationRule.objects.filter(pk=rule.pk).update(
        last_run_at=run.created_at, last_run_status=status, run_count=F("run_count") + 1
    )
    return run


def _claim_github(rule, event, trigger_type):
    """Record that the rule ran for the event's development link; False when it already did."""
    link_id = (event.get("github") or {}).get("link_id")
    if not link_id:
        return True
    with transaction.atomic():
        link = IssueDevelopmentLink.objects.select_for_update().filter(pk=link_id).first()
        if link is None:
            return True
        metadata = dict(link.metadata or {})
        applied = {key: list(value) for key, value in dict(metadata.get(GITHUB_APPLIED_METADATA_KEY) or {}).items()}
        if str(rule.id) in applied.get(trigger_type, []):
            return False
        applied[trigger_type] = [*applied.get(trigger_type, []), str(rule.id)]
        metadata[GITHUB_APPLIED_METADATA_KEY] = applied
        # update(): BaseModel.save() would clear created_by without a current user
        IssueDevelopmentLink.objects.filter(pk=link.pk).update(metadata=metadata)
    return True


def _event_actor(event):
    actor_id = event.get("actor_id")
    if not actor_id:
        return None
    return User.objects.filter(pk=actor_id).first()


def condition_context(issue, event, today):
    return ConditionContext(snapshot(issue), issue.state.group if issue.state_id else None, event, today)


def run_rule(
    rule, issue, event, trigger_type, run_id=None, dedupe_key=None, check_trigger=True, condition_issue=None
):
    """Run one rule for one work item. Returns the ``AutomationRun`` or None when nothing was logged.

    ``condition_issue`` is the work item as it was when the event happened: every rule of one event checks its
    conditions against it, so a rule doesn't see what an earlier rule of the same event just changed (two rules
    that undo each other would otherwise both run and double the follow-up events at each level). The actions
    apply to ``issue``, the current state.
    """
    started = time.monotonic()
    event = {**event, "trigger": trigger_type}
    if check_trigger and not trigger_matches(rule, event, trigger_type):
        return None

    depth = int(event.get("depth") or 0)
    if depth >= R.MAX_DEPTH:
        return record_run(
            rule,
            issue,
            event,
            trigger_type,
            AutomationRun.STATUS_SKIPPED,
            error=f"Loop protection: the event is {depth} automation steps deep (limit {R.MAX_DEPTH}).",
            started=started,
            run_id=run_id,
            dedupe_key=dedupe_key,
        )
    if event.get("origin") == ORIGIN_AUTOMATION and not rule.allow_automation_triggers:
        return record_run(
            rule,
            issue,
            event,
            trigger_type,
            AutomationRun.STATUS_SKIPPED,
            error="The event was caused by an automation and this rule doesn't allow automation triggers.",
            started=started,
            run_id=run_id,
            dedupe_key=dedupe_key,
        )

    today = local_today(issue.workspace)
    if not matches(rule.conditions, condition_context(condition_issue or issue, event, today)):
        return record_run(
            rule,
            issue,
            event,
            trigger_type,
            AutomationRun.STATUS_NO_MATCH,
            started=started,
            run_id=run_id,
            dedupe_key=dedupe_key,
        )

    if trigger_type in R.GITHUB_TRIGGERS and not _claim_github(rule, event, trigger_type):
        return None  # already ran for this link (re-delivered or repeated webhook)

    actor, note = resolve_run_as(rule, issue.project_id)
    event_actor = _event_actor(event)
    ctx = ActionContext(
        rule=rule,
        issue=issue,
        event=event,
        actor=actor,
        event_actor=event_actor,
        today=today,
        smart_values=smart_values(issue, snapshot(issue), rule, event, event_actor, today),
        origin_url=web_base_url() or None,
    )

    results = []
    fatal = None
    for action in rule.actions or []:
        action_type = action.get("type")
        if fatal is not None:
            results.append({"type": action_type, "status": "skipped", "message": "Not run: " + fatal})
            continue
        handler = HANDLERS.get(action_type)
        if handler is None:
            results.append({"type": action_type, "status": "error", "message": "Unknown action type."})
            continue
        try:
            ctx.refresh()
            with transaction.atomic():
                message = handler(ctx, action.get("config") or {})
            results.append({"type": action_type, "status": "success", "message": _short(message)})
        except ActionSkipped as e:
            results.append({"type": action_type, "status": "skipped", "message": _short(e)})
        except FatalActionError as e:
            fatal = _short(e)
            results.append({"type": action_type, "status": "error", "message": fatal})
        except Exception as e:  # noqa: BLE001 - one failing action must not stop the run
            logger.warning(
                "Automation action failed",
                extra={"rule_id": str(rule.id), "action": action_type, "error": str(e)[:200]},
            )
            results.append({"type": action_type, "status": "error", "message": _error_message(e)})

    errors = sum(1 for r in results if r["status"] == "error")
    if not errors:
        status = AutomationRun.STATUS_SUCCESS
    elif errors == len(results):
        status = AutomationRun.STATUS_ERROR
    else:
        status = AutomationRun.STATUS_PARTIAL
    # the run's error: the failing actions' messages, after the run-as note (owner fallback) when there is one
    error = " ".join([*([note] if note else []), *(r["message"] for r in results if r["status"] == "error")])
    return record_run(
        rule,
        ctx.issue,
        event,
        trigger_type,
        status,
        actions=results,
        error=error or None,
        started=started,
        run_id=run_id,
        dedupe_key=dedupe_key,
    )


def _all_children_closed(parent_id):
    children = Issue.issue_objects.filter(parent_id=parent_id)
    return children.exists() and not children.exclude(state__group__in=list(R.CLOSED_STATE_GROUPS)).exists()


def dispatch(event):
    """Run every rule for the event's triggers. Returns the runs that were logged."""
    issue = load_issue(event.get("issue_id"), event.get("project_id"))
    if issue is None:
        return []
    runs = []
    target_rule_id = event.get("target_rule_id")
    # conditions are checked against the work item as it was when the event happened (see run_rule)
    event_issue = issue
    for trigger_type in event.get("triggers") or []:
        if trigger_type not in R.TRIGGERS:
            continue
        for rule in rules_for(issue.workspace_id, issue.project_id, trigger_type, rule_id=target_rule_id):
            try:
                run = run_rule(
                    rule, issue, event, trigger_type, run_id=event.get("run_id"), condition_issue=event_issue
                )
            except Exception as e:  # noqa: BLE001
                logger.exception("Automation rule failed", extra={"rule_id": str(rule.id)})
                run = record_run(rule, issue, event, trigger_type, AutomationRun.STATUS_ERROR, error=str(e))
            if run is not None:
                runs.append(run)
            refreshed = load_issue(issue.id)
            if refreshed is None:
                return runs
            issue = refreshed

    # the parent's last open child was just completed or cancelled
    if R.T_STATE_CHANGED in (event.get("triggers") or []) and issue.parent_id and not target_rule_id:
        new_state = ((event.get("changes") or {}).get("state") or {}).get("new")
        if issue.state_id and str(issue.state_id) == str(new_state) and issue.state.group in R.CLOSED_STATE_GROUPS:
            if has_rules(issue.workspace_id, issue.project_id, [R.T_SUB_WORK_ITEMS_COMPLETED]) and (
                _all_children_closed(issue.parent_id)
            ):
                runs += dispatch(
                    {
                        **event,
                        "issue_id": str(issue.parent_id),
                        "project_id": None,
                        "triggers": [R.T_SUB_WORK_ITEMS_COMPLETED],
                        "changes": {},
                        "summary": f"All sub-work items of the parent are done (last: {issue.name})"[:200],
                    }
                )
    return runs
