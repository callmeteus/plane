# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Processes GitHub App webhook deliveries (already verified and deduplicated by the webhook view)."""

# Python imports
import logging

# Third party imports
from celery import shared_task

# Module imports
from plane.utils.github_development import process_event

logger = logging.getLogger("plane.worker")


@shared_task
def process_github_webhook(event, payload, delivery_id=None):
    try:
        return process_event(event, payload)
    except Exception:
        logger.exception("GitHub webhook task failed", extra={"event": event, "delivery_id": delivery_id})
        return "error"
