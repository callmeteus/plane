# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A plugin's own Celery tasks live in ``tasks.py``: the settings add ``plane.plugins.<id>.tasks`` to
``CELERY_IMPORTS`` so the worker registers them (this one only exists to prove that in the tests)."""

# Third party imports
from celery import shared_task


@shared_task
def example_ping():
    return "pong"
