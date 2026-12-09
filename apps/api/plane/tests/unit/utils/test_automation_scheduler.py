# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Time-based automation rules: next run computation, scheduled runs, due dates, retention."""

from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from plane.bgtasks.automation_task import purge_automation_runs, run_automation_scheduler
from plane.db.models import AutomationRule, AutomationRun, Issue
from plane.tests.automation_helpers import make_issue, make_project, make_rule, make_states, sync_pipeline
from plane.utils.automation.scheduler import compute_next_run, due_date_dedupe_key, next_run_at, run_due_rules

UTC = dt_timezone.utc
SAO_PAULO = ZoneInfo("America/Sao_Paulo")  # UTC-3, no DST
NEW_YORK = ZoneInfo("America/New_York")


def _utc(*args):
    return datetime(*args, tzinfo=UTC)


@pytest.mark.unit
class TestNextRunAt:
    def test_daily_in_workspace_timezone(self):
        schedule = {"frequency": "daily", "time": "09:00", "weekdays": []}
        # 2026-12-09 10:00 UTC = 07:00 in São Paulo: today at 09:00 local = 12:00 UTC
        assert next_run_at(schedule, SAO_PAULO, _utc(2026, 12, 9, 10, 0)) == _utc(2026, 12, 9, 12, 0)
        # exactly at the time: the next day
        assert next_run_at(schedule, SAO_PAULO, _utc(2026, 12, 9, 12, 0)) == _utc(2026, 12, 10, 12, 0)
        # 23:30 UTC on the 9th is still the 9th (20:30) locally: next is the 10th
        assert next_run_at(schedule, SAO_PAULO, _utc(2026, 12, 9, 23, 30)) == _utc(2026, 12, 10, 12, 0)

    def test_weekly_days_are_monday_based(self):
        # 2026-12-09 is a Wednesday (2); 0 = Monday, 4 = Friday, 6 = Sunday
        schedule = {"frequency": "weekly", "time": "08:30", "weekdays": [0, 4]}
        assert next_run_at(schedule, UTC, _utc(2026, 12, 9, 12, 0)) == _utc(2026, 12, 11, 8, 30)  # Friday
        assert next_run_at(schedule, UTC, _utc(2026, 12, 11, 9, 0)) == _utc(2026, 12, 14, 8, 30)  # Monday
        sunday = {"frequency": "weekly", "time": "00:00", "weekdays": [6]}
        assert next_run_at(sunday, UTC, _utc(2026, 12, 9, 12, 0)) == _utc(2026, 12, 13, 0, 0)
        # same weekday, later today
        wednesday = {"frequency": "weekly", "time": "18:00", "weekdays": [2]}
        assert next_run_at(wednesday, UTC, _utc(2026, 12, 9, 12, 0)) == _utc(2026, 12, 9, 18, 0)
        # same weekday, time passed: next week
        assert next_run_at(wednesday, UTC, _utc(2026, 12, 9, 19, 0)) == _utc(2026, 12, 16, 18, 0)

    def test_weekly_uses_the_local_weekday(self):
        # Friday 01:00 UTC is still Thursday 22:00 in São Paulo
        schedule = {"frequency": "weekly", "time": "23:00", "weekdays": [3]}  # Thursday
        assert next_run_at(schedule, SAO_PAULO, _utc(2026, 12, 11, 1, 0)) == _utc(2026, 12, 11, 2, 0)

    def test_hourly(self):
        schedule = {"frequency": "hourly", "time": "00:15", "weekdays": []}
        assert next_run_at(schedule, UTC, _utc(2026, 12, 9, 10, 0)) == _utc(2026, 12, 9, 10, 15)
        assert next_run_at(schedule, UTC, _utc(2026, 12, 9, 10, 15)) == _utc(2026, 12, 9, 11, 15)
        # India is UTC+5:30: minute 15 local = minute 45 UTC
        assert next_run_at(schedule, ZoneInfo("Asia/Kolkata"), _utc(2026, 12, 9, 10, 0)) == _utc(2026, 12, 9, 10, 45)
        # restricted to Mondays
        monday = {"frequency": "hourly", "time": "00:00", "weekdays": [0]}
        assert next_run_at(monday, UTC, _utc(2026, 12, 9, 10, 0)) == _utc(2026, 12, 14, 0, 0)

    def test_dst(self):
        # New York switches to DST on 2027-03-14: 09:00 local is 14:00 UTC before and 13:00 UTC after
        schedule = {"frequency": "daily", "time": "09:00", "weekdays": []}
        assert next_run_at(schedule, NEW_YORK, _utc(2027, 3, 13, 15, 0)) == _utc(2027, 3, 14, 13, 0)
        assert next_run_at(schedule, NEW_YORK, _utc(2027, 3, 12, 15, 0)) == _utc(2027, 3, 13, 14, 0)


@pytest.fixture
def env(db, workspace, create_user):
    workspace.timezone = "America/Sao_Paulo"
    workspace.save()
    project = make_project(workspace, create_user, "WEB")
    states = make_states(project)
    return {"workspace": workspace, "project": project, "states": states, "user": create_user}


@pytest.fixture
def pipeline():
    with sync_pipeline() as mocks:
        yield mocks


@pytest.mark.unit
@pytest.mark.django_db
class TestComputeNextRun:
    def test_rule_kinds(self, env):
        now = _utc(2026, 12, 9, 10, 0)
        scheduled = make_rule(
            env["workspace"],
            env["project"],
            trigger="scheduled",
            config={"schedule": {"frequency": "daily", "time": "09:00", "weekdays": []}},
        )
        assert compute_next_run(scheduled, after=now) == _utc(2026, 12, 9, 12, 0)
        due = make_rule(env["workspace"], env["project"], trigger="due_date_approaching", config={"days_before": 1})
        # due date rules are checked once a day at 08:00 workspace time
        assert compute_next_run(due, after=now) == _utc(2026, 12, 9, 11, 0)
        assert compute_next_run(make_rule(env["workspace"], env["project"], trigger="manual"), after=now) is None
        scheduled.is_enabled = False
        assert compute_next_run(scheduled, after=now) is None


@pytest.mark.unit
@pytest.mark.django_db
class TestScheduledRules:
    def _scheduled(self, env, conditions=None, actions=None, **extra):
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="scheduled",
            config={"schedule": {"frequency": "hourly", "time": "00:00", "weekdays": []}},
            conditions=conditions,
            actions=actions or [{"type": "set_priority", "config": {"priority": "high"}}],
            **extra,
        )
        AutomationRule.objects.filter(pk=rule.pk).update(next_run_at=timezone.now() - timedelta(minutes=1))
        return rule

    def test_runs_due_rules_on_matching_items_and_moves_next_run(self, env, pipeline):
        stale = make_issue(env["project"], env["states"]["todo"], name="Stale")
        done = make_issue(env["project"], env["states"]["done"], name="Done")
        rule = self._scheduled(
            env,
            conditions={"match": "all", "items": [{"field": "state_group", "operator": "in", "value": ["unstarted"]}]},
        )
        not_due = self._scheduled(env)
        AutomationRule.objects.filter(pk=not_due.pk).update(next_run_at=timezone.now() + timedelta(hours=1))

        assert run_automation_scheduler() == 1
        assert Issue.objects.get(pk=stale.pk).priority == "high"
        assert Issue.objects.get(pk=done.pk).priority == "none"
        [run] = AutomationRun.objects.filter(rule=rule)
        assert run.issue_id == stale.id and run.trigger_type == "scheduled" and run.status == "success"
        rule.refresh_from_db()
        assert rule.next_run_at > timezone.now()
        assert not AutomationRun.objects.filter(rule=not_due).exists()
        # not due anymore
        assert run_due_rules() == 0

    def test_cap_and_oldest_first(self, env, pipeline):
        issues = [make_issue(env["project"], env["states"]["todo"], name=f"#{i}") for i in range(3)]
        rule = self._scheduled(env)
        with patch("plane.utils.automation.registry.SCHEDULED_ITEMS_CAP", 2):
            run_due_rules()
        assert set(AutomationRun.objects.filter(rule=rule).values_list("issue_id", flat=True)) == {
            issues[0].id,
            issues[1].id,
        }

    def test_nothing_matched_logs_one_no_match_run(self, env, pipeline):
        rule = self._scheduled(env)
        run_due_rules()
        [run] = AutomationRun.objects.filter(rule=rule)
        assert run.status == "no_match" and run.issue_id is None

    def test_disabled_and_archived_project_rules_do_not_run(self, env, pipeline):
        make_issue(env["project"], env["states"]["todo"])
        rule = self._scheduled(env, is_enabled=False)
        assert run_due_rules() == 0
        AutomationRule.objects.filter(pk=rule.pk).update(is_enabled=True)
        env["project"].archived_at = timezone.now()
        env["project"].save()
        assert run_due_rules() == 0
        env["project"].archived_at = None
        env["project"].save()
        assert run_due_rules() == 1

    def test_workspace_rule_limited_to_projects(self, env, pipeline):
        other = make_project(env["workspace"], env["user"], "OPS")
        other_states = make_states(other)
        mine = make_issue(env["project"], env["states"]["todo"])
        theirs = make_issue(other, other_states["todo"])
        rule = make_rule(
            env["workspace"],
            trigger="scheduled",
            project_ids=[str(other.id)],
            config={"schedule": {"frequency": "daily", "time": "09:00", "weekdays": []}},
            actions=[{"type": "set_priority", "config": {"priority": "low"}}],
        )
        AutomationRule.objects.filter(pk=rule.pk).update(next_run_at=timezone.now() - timedelta(minutes=1))
        run_due_rules()
        assert Issue.objects.get(pk=theirs.pk).priority == "low"
        assert Issue.objects.get(pk=mine.pk).priority == "none"


@pytest.mark.unit
@pytest.mark.django_db
class TestDueDateApproaching:
    def test_fires_once_per_item_and_day(self, env, pipeline):
        today = timezone.now().astimezone(ZoneInfo("America/Sao_Paulo")).date()
        tomorrow = today + timedelta(days=1)
        due = make_issue(env["project"], env["states"]["todo"], name="Due", target_date=tomorrow)
        later = make_issue(
            env["project"], env["states"]["todo"], name="Later", target_date=tomorrow + timedelta(days=1)
        )
        closed = make_issue(env["project"], env["states"]["done"], name="Closed", target_date=tomorrow)
        rule = make_rule(
            env["workspace"],
            env["project"],
            trigger="due_date_approaching",
            config={"days_before": 1},
            actions=[{"type": "add_comment", "config": {"body": "Due {{work_item.key}}"}}],
        )

        def run():
            AutomationRule.objects.filter(pk=rule.pk).update(next_run_at=timezone.now() - timedelta(minutes=1))
            return run_due_rules()

        run()
        [first] = AutomationRun.objects.filter(rule=rule)
        assert first.issue_id == due.id
        assert first.dedupe_key == due_date_dedupe_key(due.id, today)
        assert first.trigger_type == "due_date_approaching"
        # the rule was edited / the scheduler ran again the same day: no second run
        run()
        assert AutomationRun.objects.filter(rule=rule).count() == 1
        assert not AutomationRun.objects.filter(issue__in=[later, closed]).exists()

    def test_dedupe_key_is_unique_per_rule(self, env, pipeline):
        issue = make_issue(env["project"], env["states"]["todo"])
        rule = make_rule(env["workspace"], env["project"], trigger="due_date_approaching", config={"days_before": 1})
        from plane.utils.automation.engine import record_run

        key = due_date_dedupe_key(issue.id, date(2026, 12, 9))
        event = {"depth": 0, "summary": "x"}
        assert record_run(rule, issue, event, "due_date_approaching", "success", dedupe_key=key) is not None
        assert record_run(rule, issue, event, "due_date_approaching", "success", dedupe_key=key) is None
        assert AutomationRun.objects.filter(rule=rule).count() == 1


@pytest.mark.unit
@pytest.mark.django_db
def test_purge_keeps_30_days(env):
    rule = make_rule(env["workspace"], env["project"], trigger="manual")
    old = AutomationRun.objects.create(rule=rule, workspace=env["workspace"], trigger_type="manual", status="success")
    recent = AutomationRun.objects.create(
        rule=rule, workspace=env["workspace"], trigger_type="manual", status="success"
    )
    AutomationRun.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
    AutomationRun.objects.filter(pk=recent.pk).update(created_at=timezone.now() - timedelta(days=29))
    assert purge_automation_runs() == 1
    assert list(AutomationRun.objects.values_list("id", flat=True)) == [recent.id]


@pytest.mark.unit
def test_beat_schedule_registers_the_tasks():
    from plane.celery import app

    tasks = {entry["task"] for entry in app.conf.beat_schedule.values()}
    assert "plane.bgtasks.automation_task.run_automation_scheduler" in tasks
    assert "plane.bgtasks.automation_task.purge_automation_runs" in tasks
