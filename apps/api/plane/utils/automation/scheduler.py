# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Time-based rules: ``scheduled`` and ``due_date_approaching``.

Both keep ``AutomationRule.next_run_at`` (UTC), computed in the workspace's timezone when the rule is saved and
after every run. A Celery beat task (``run_automation_scheduler``, every 5 minutes) picks the enabled rules whose
``next_run_at`` has passed, moves ``next_run_at`` forward first (under a row lock, so two overlapping beats never
run a rule twice) and then runs them:

- ``scheduled``: selects the work items of the rule's project(s) that match its conditions, oldest first, at most
  ``SCHEDULED_ITEMS_CAP`` (200), and runs the actions on each (one run per item; one ``no_match`` run when nothing
  matched). Schedules: ``hourly`` (every hour at minute MM of ``time``), ``daily`` (every day at ``time``),
  ``weekly`` (at ``time`` on ``weekdays``). ``weekdays`` use 0 = Monday ... 6 = Sunday (Python's ``weekday()``)
  and, when given, also restrict hourly and daily schedules.
- ``due_date_approaching``: once a day at ``DUE_DATE_CHECK_TIME`` (workspace time), every open work item whose
  target date is ``days_before`` days after today (workspace time). Each item fires at most once per rule and day
  (``AutomationRun.dedupe_key``), even when the rule is edited and runs again the same day.
"""

# Python imports
import logging
from datetime import datetime, time as dt_time, timedelta, timezone as dt_timezone

# Django imports
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

# Module imports
from plane.db.models import AutomationRule, AutomationRun, Issue, Project
from plane.utils.automation import registry as R
from plane.utils.automation.conditions import ORIGIN_SYSTEM, to_q
from plane.utils.automation.engine import load_issue, record_run, run_rule
from plane.utils.automation.items import local_today, workspace_timezone

logger = logging.getLogger("plane.worker")

DUE_DATE_CHECK_TIME = "08:00"
RUN_RETENTION_DAYS = 30


def _weekday(day):
    """0 = Monday ... 6 = Sunday (the contract's convention, Python's ``weekday()``)."""
    return day.weekday()


def next_run_at(schedule, tz, after):
    """The first time strictly after ``after`` (aware) at which the schedule fires, in UTC."""
    hour, minute = (int(part) for part in schedule["time"].split(":"))
    weekdays = set(schedule.get("weekdays") or [])
    frequency = schedule.get("frequency")
    local_after = after.astimezone(tz)

    if frequency == "hourly":
        # walk in UTC hour steps so DST changes neither skip nor repeat an hour
        candidate = local_after.replace(minute=minute, second=0, microsecond=0).astimezone(dt_timezone.utc)
        if candidate <= after:
            candidate += timedelta(hours=1)
        for _ in range(24 * 8 + 2):
            if not weekdays or _weekday(candidate.astimezone(tz)) in weekdays:
                return candidate
            candidate += timedelta(hours=1)
        return None

    for offset in range(0, 9):
        day = local_after.date() + timedelta(days=offset)
        if (frequency == "weekly" or weekdays) and _weekday(day) not in weekdays:
            continue
        candidate = datetime.combine(day, dt_time(hour, minute), tzinfo=tz).astimezone(dt_timezone.utc)
        if candidate > after:
            return candidate
    return None


def compute_next_run(rule, after=None):
    """``next_run_at`` for a rule (None for rules that are not time-based or disabled)."""
    if not rule.is_enabled or rule.trigger_type not in R.SCHEDULER_TRIGGERS:
        return None
    after = after or timezone.now()
    tz = workspace_timezone(rule.workspace)
    if rule.trigger_type == R.T_SCHEDULED:
        schedule = (rule.trigger_config or {}).get("schedule")
        if not schedule:
            return None
        return next_run_at(schedule, tz, after)
    return next_run_at({"frequency": "daily", "time": DUE_DATE_CHECK_TIME, "weekdays": []}, tz, after)


def rule_project_ids(rule):
    if rule.scope == AutomationRule.SCOPE_PROJECT:
        return [rule.project_id] if rule.project_id else []
    projects = Project.objects.filter(workspace_id=rule.workspace_id, archived_at__isnull=True)
    if rule.project_ids:
        projects = projects.filter(pk__in=rule.project_ids)
    return list(projects.values_list("id", flat=True))


def _system_event(rule, issue, trigger_type, summary):
    return {
        "workspace_id": str(rule.workspace_id),
        "project_id": str(issue.project_id) if issue else None,
        "issue_id": str(issue.id) if issue else None,
        "triggers": [trigger_type],
        "changes": {},
        "actor_id": None,
        "origin": ORIGIN_SYSTEM,
        "depth": 0,
        "rule_id": None,
        "github": None,
        "url": None,
        "summary": summary,
    }


def run_scheduled_rule(rule, now=None):
    """Run a ``scheduled`` rule on the matching work items. Returns the runs."""
    now = now or timezone.now()
    today = local_today(rule.workspace, now)
    issue_ids = list(
        Issue.issue_objects.filter(workspace_id=rule.workspace_id, project_id__in=rule_project_ids(rule))
        .filter(to_q(rule.conditions, today))
        .order_by("created_at")
        .values_list("id", flat=True)[: R.SCHEDULED_ITEMS_CAP]
    )
    summary = "Scheduled run"
    runs = []
    for issue_id in issue_ids:
        issue = load_issue(issue_id)
        if issue is None:
            continue
        run = run_rule(rule, issue, _system_event(rule, issue, R.T_SCHEDULED, summary), R.T_SCHEDULED)
        if run is not None:
            runs.append(run)
    if not issue_ids:
        runs.append(
            record_run(
                rule,
                None,
                _system_event(rule, None, R.T_SCHEDULED, "Scheduled run: no work item matched"),
                R.T_SCHEDULED,
                AutomationRun.STATUS_NO_MATCH,
            )
        )
    return runs


def due_date_dedupe_key(issue_id, day):
    return f"due_date:{issue_id}:{day.isoformat()}"


def run_due_date_rule(rule, now=None):
    """Fire ``due_date_approaching`` for the open work items due ``days_before`` days from today (once per item
    and day)."""
    now = now or timezone.now()
    today = local_today(rule.workspace, now)
    days_before = int((rule.trigger_config or {}).get("days_before", 1) or 0)
    due = today + timedelta(days=days_before)
    issue_ids = list(
        Issue.issue_objects.filter(
            workspace_id=rule.workspace_id, project_id__in=rule_project_ids(rule), target_date=due
        )
        .exclude(state__group__in=list(R.CLOSED_STATE_GROUPS))
        .filter(to_q(rule.conditions, today))
        .order_by("created_at")
        .values_list("id", flat=True)[: R.SCHEDULED_ITEMS_CAP]
    )
    keys = {issue_id: due_date_dedupe_key(issue_id, today) for issue_id in issue_ids}
    done = set(
        AutomationRun.objects.filter(rule=rule, dedupe_key__in=list(keys.values())).values_list("dedupe_key", flat=True)
    )
    runs = []
    for issue_id, key in keys.items():
        if key in done:
            continue
        issue = load_issue(issue_id)
        if issue is None:
            continue
        summary = f"Due {due.isoformat()} ({days_before} day(s) away)"
        run = run_rule(
            rule,
            issue,
            _system_event(rule, issue, R.T_DUE_DATE_APPROACHING, summary),
            R.T_DUE_DATE_APPROACHING,
            dedupe_key=key,
        )
        if run is not None:
            runs.append(run)
    return runs


def _claim(rule_id, now):
    """Lock a due rule and move its ``next_run_at`` forward; None when another worker has it or it isn't due."""
    with transaction.atomic():
        rule = (
            AutomationRule.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(pk=rule_id, is_enabled=True, next_run_at__lte=now)
            .select_related("workspace", "project")
            .first()
        )
        if rule is None:
            return None
        rule.next_run_at = compute_next_run(rule, after=now)
        AutomationRule.objects.filter(pk=rule.pk).update(next_run_at=rule.next_run_at)
        return rule


def run_due_rules(now=None):
    """The beat entry point: run every time-based rule that is due. Returns the number of rules run."""
    now = now or timezone.now()
    rule_ids = list(
        AutomationRule.objects.filter(
            is_enabled=True,
            trigger_type__in=list(R.SCHEDULER_TRIGGERS),
            next_run_at__lte=now,
            workspace__deleted_at__isnull=True,
        )
        .filter(
            Q(scope=AutomationRule.SCOPE_WORKSPACE)
            | Q(project__deleted_at__isnull=True, project__archived_at__isnull=True)
        )
        .order_by("next_run_at")
        .values_list("id", flat=True)
    )
    count = 0
    for rule_id in rule_ids:
        rule = _claim(rule_id, now)
        if rule is None:
            continue
        try:
            if rule.trigger_type == R.T_SCHEDULED:
                run_scheduled_rule(rule, now)
            else:
                run_due_date_rule(rule, now)
            count += 1
        except Exception:
            logger.exception("Scheduled automation failed", extra={"rule_id": str(rule.id)})
    return count


def purge_old_runs(now=None, days=RUN_RETENTION_DAYS):
    """Delete execution log entries older than ``days``. Returns how many were deleted."""
    cutoff = (now or timezone.now()) - timedelta(days=days)
    deleted, _ = AutomationRun.all_objects.filter(created_at__lt=cutoff).delete()
    return deleted
