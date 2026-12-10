# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery tasks of the plugin framework (listed in ``CELERY_IMPORTS``; scheduled in ``plane/celery.py``).

- :func:`schedule_plugin_syncs` (every 5 minutes): queues :func:`sync_project_plugin` for every due link.
- :func:`sync_project_plugin`: one sync of a link, under a lock so two runs of a link never overlap.
- :func:`purge_plugin_sync_runs` (daily): deletes runs older than 30 days.
"""

# Python imports
import logging
from datetime import timedelta

# Django imports
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import InstancePlugin, PluginSyncRun, ProjectPluginLink, WorkspacePlugin

logger = logging.getLogger("plane.worker")

LOCK_PREFIX = "plugin_sync_lock"
# a run that takes longer than this (a crashed worker) no longer blocks the link
LOCK_TIMEOUT_SECONDS = 60 * 60
RUN_RETENTION_DAYS = 30
MAX_LINKS_PER_TICK = 500


def lock_key(link_id):
    return f"{LOCK_PREFIX}:{link_id}"


def acquire_lock(link_id):
    return cache.add(lock_key(link_id), "1", timeout=LOCK_TIMEOUT_SECONDS)


def release_lock(link_id):
    cache.delete(lock_key(link_id))


def is_locked(link_id):
    return cache.get(lock_key(link_id)) is not None


def due_links(now=None):
    """Enabled links of instance- and workspace-enabled plugins whose next sync is due."""
    from plane.plugins.registry import get_plugin

    now = now or timezone.now()
    instance_enabled = [
        plugin_id
        for plugin_id in InstancePlugin.objects.filter(is_enabled=True).values_list("plugin_id", flat=True)
        if get_plugin(plugin_id) is not None and get_plugin(plugin_id).is_importer
    ]
    enabled_workspaces = WorkspacePlugin.objects.filter(plugin_id__in=instance_enabled, is_enabled=True).values_list(
        "workspace_id", "plugin_id"
    )
    pairs = Q(pk__in=[])
    for workspace_id, plugin_id in enabled_workspaces:
        pairs |= Q(workspace_id=workspace_id, plugin_id=plugin_id)
    return (
        ProjectPluginLink.objects.filter(pairs)
        .filter(is_enabled=True, project__archived_at__isnull=True)
        .filter(Q(next_sync_at__isnull=True) | Q(next_sync_at__lte=now))
        .order_by("next_sync_at")[:MAX_LINKS_PER_TICK]
    )


@shared_task
def schedule_plugin_syncs():
    now = timezone.now()
    queued = 0
    for link in due_links(now):
        if is_locked(link.id):
            continue
        interval = max(int(link.sync_interval_minutes or 0), 5)
        # pushed forward now so the next tick does not queue it again while it waits in the queue
        ProjectPluginLink.objects.filter(pk=link.pk).update(next_sync_at=now + timedelta(minutes=interval))
        sync_project_plugin.delay(str(link.id), PluginSyncRun.TRIGGER_SCHEDULED)
        queued += 1
    return queued


@shared_task
def sync_project_plugin(link_id, trigger=PluginSyncRun.TRIGGER_SCHEDULED):
    """Sync one link. Returns the run id, or None when the link is gone or already syncing."""
    from plane.plugins.importer.engine import sync_link

    link = ProjectPluginLink.objects.filter(pk=link_id, is_enabled=True).select_related("project__workspace").first()
    if link is None:
        return None
    if not acquire_lock(link.id):
        logger.info("Plugin sync already running", extra={"link": str(link_id)})
        return None
    try:
        run = sync_link(link, trigger=trigger)
        return str(run.id)
    finally:
        release_lock(link.id)


@shared_task
def purge_plugin_sync_runs():
    cutoff = timezone.now() - timedelta(days=RUN_RETENTION_DAYS)
    deleted, _ = PluginSyncRun.all_objects.filter(started_at__lt=cutoff).delete()
    return deleted
