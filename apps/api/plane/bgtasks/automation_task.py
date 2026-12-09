# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery tasks of the automation engine (``plane.utils.automation``)."""

# Third party imports
from celery import shared_task

# Module imports
from plane.utils.exception_logger import log_exception


@shared_task
def automation_dispatch(event):
    """Run the rules of one event (work item activity, GitHub development event or manual run)."""
    from plane.utils.automation.engine import dispatch

    try:
        dispatch(event)
    except Exception as e:
        log_exception(e)


@shared_task
def run_automation_scheduler():
    """Every 5 minutes: run the due ``scheduled`` and ``due_date_approaching`` rules."""
    from plane.utils.automation.scheduler import run_due_rules

    try:
        return run_due_rules()
    except Exception as e:
        log_exception(e)


@shared_task
def purge_automation_runs():
    """Daily: drop execution log entries older than 30 days."""
    from plane.utils.automation.scheduler import purge_old_runs

    return purge_old_runs()
