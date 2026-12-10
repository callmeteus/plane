# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.conf import settings

from plane.celery import app


@pytest.mark.unit
def test_every_scheduled_task_module_is_imported_by_the_worker():
    """The worker only registers tasks from CELERY_IMPORTS (and autodiscovered tasks.py); a beat entry or a
    .delay() for a module outside it is received as "unregistered task" and silently dropped."""
    imported = set(settings.CELERY_IMPORTS)
    for entry in app.conf.beat_schedule.values():
        module = entry["task"].rsplit(".", 1)[0]
        assert module in imported, f"{module} is scheduled but missing from CELERY_IMPORTS"


@pytest.mark.unit
def test_automation_tasks_are_imported_by_the_worker():
    assert "plane.bgtasks.automation_task" in settings.CELERY_IMPORTS
    assert "plane.bgtasks.github_webhook_task" in settings.CELERY_IMPORTS
