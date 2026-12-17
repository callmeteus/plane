# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Celery tasks of the plugin framework (listed in ``CELERY_IMPORTS``; scheduled in ``plane/celery.py``).

- :func:`schedule_plugin_syncs` (every 5 minutes): closes runs left behind by a dead worker
  (:func:`close_interrupted_runs`), then queues :func:`sync_project_plugin` for every due link.
- :func:`sync_project_plugin`: one sync of a link, under a lock so two runs of a link never overlap.
- :func:`purge_plugin_sync_runs` (daily): deletes runs older than 30 days.

The lock (:class:`SyncLock`) holds a token of its run and expires after :data:`LOCK_TIMEOUT_SECONDS`; the run
extends it while it makes progress (the engine's heartbeat, every page / item / download). A worker killed mid-sync
(a release recreates the worker) stops extending it, so the link is free again within minutes: the next scheduler
tick closes its run as ``error`` (:data:`INTERRUPTED_MESSAGE`) and queues the link again at once.

The sync task is acknowledged before it runs (Celery's default), so a killed worker does not get it redelivered:
with ``acks_late`` a run longer than RabbitMQ's ``consumer_timeout`` (30 minutes) would be redelivered over and
over, and ``reject_on_worker_lost`` would requeue a run that kills its worker (out of memory) forever. The
scheduler requeues the link instead; the run is idempotent (cursor saved after every page, items mapped in
``ExternalObjectMap``), so it continues where the dead one stopped.
"""

# Python imports
import logging
import time
import uuid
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
# a run that shows no progress for this long (a dead worker) no longer blocks the link
LOCK_TIMEOUT_SECONDS = 5 * 60
# the heartbeat extends the lock at most this often
HEARTBEAT_SECONDS = 30
RUN_RETENTION_DAYS = 30
MAX_LINKS_PER_TICK = 500
INTERRUPTED_MESSAGE = "Interrupted (the worker restarted before the sync finished). It continues on the next sync."


def lock_key(link_id):
    return f"{LOCK_PREFIX}:{link_id}"


def acquire_lock(link_id, token="1"):
    return cache.add(lock_key(link_id), token, timeout=LOCK_TIMEOUT_SECONDS)


def release_lock(link_id, token=None):
    """Delete the lock of ``link_id``; with ``token``, only when it is still that run's lock."""
    if token is None or cache.get(lock_key(link_id)) == token:
        cache.delete(lock_key(link_id))


def is_locked(link_id):
    return cache.get(lock_key(link_id)) is not None


class SyncLock:
    """The lock of one run of a link. :meth:`heartbeat` (passed to the engine) extends it while the run works."""

    def __init__(self, link_id, clock=time.monotonic):
        self.link_id = link_id
        self.token = uuid.uuid4().hex
        self.clock = clock
        self._beat_at = None

    def acquire(self):
        if not acquire_lock(self.link_id, self.token):
            return False
        self._beat_at = self.clock()
        return True

    def heartbeat(self):
        """Extend the lock (at most every :data:`HEARTBEAT_SECONDS`). It expired while the run was stuck: taken
        again when still free, else another run of the link started and this one stops (``SyncInterrupted``)."""
        from plane.plugins.importer.engine import SyncInterrupted

        now = self.clock()
        if self._beat_at is not None and now - self._beat_at < HEARTBEAT_SECONDS:
            return
        key = lock_key(self.link_id)
        holder = cache.get(key)
        if holder == self.token:
            cache.touch(key, LOCK_TIMEOUT_SECONDS)
        elif holder is not None or not cache.add(key, self.token, timeout=LOCK_TIMEOUT_SECONDS):
            raise SyncInterrupted("Stopped: another sync of this link started while this one was not responding.")
        self._beat_at = now

    def release(self):
        release_lock(self.link_id, self.token)


def _close_runs(link_id, now):
    """Close the ``running`` runs of ``link_id`` as ``error`` and make the link due at once. The caller made sure no
    live run holds the link (its lock is gone, or the caller holds it before its own run starts)."""
    closed = 0
    for run in PluginSyncRun.objects.filter(link_id=link_id, status=PluginSyncRun.STATUS_RUNNING):
        errors = list(run.errors or []) + [{"external_id": None, "message": INTERRUPTED_MESSAGE}]
        # only while still running: a run that just finished keeps its own result
        closed += PluginSyncRun.objects.filter(pk=run.pk, status=PluginSyncRun.STATUS_RUNNING).update(
            status=PluginSyncRun.STATUS_ERROR, finished_at=now, errors=errors
        )
    reset = ProjectPluginLink.objects.filter(pk=link_id, status=ProjectPluginLink.STATUS_SYNCING).update(
        status=ProjectPluginLink.STATUS_ERROR, last_error=INTERRUPTED_MESSAGE, next_sync_at=now
    )
    if closed or reset:
        logger.warning("Plugin sync interrupted", extra={"link": str(link_id), "runs": closed})
    return closed


def close_interrupted_runs(now=None):
    """Runs still ``running`` (and links still ``syncing``) whose link holds no lock: the worker died mid-sync.
    Returns the number of runs closed."""
    now = now or timezone.now()
    link_ids = set(PluginSyncRun.objects.filter(status=PluginSyncRun.STATUS_RUNNING).values_list("link_id", flat=True))
    link_ids |= set(
        ProjectPluginLink.objects.filter(status=ProjectPluginLink.STATUS_SYNCING).values_list("id", flat=True)
    )
    return sum(_close_runs(link_id, now) for link_id in link_ids if not is_locked(link_id))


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
    # first, so a link whose worker died is due again in this tick
    close_interrupted_runs(now)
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
    lock = SyncLock(link.id)
    if not lock.acquire():
        logger.info("Plugin sync already running", extra={"link": str(link_id)})
        return None
    try:
        # holding the lock, a run still "running" belongs to a dead worker (e.g. "sync now" before the next tick)
        _close_runs(link.id, timezone.now())
        run = sync_link(link, trigger=trigger, heartbeat=lock.heartbeat)
        return str(run.id)
    finally:
        lock.release()


@shared_task
def purge_plugin_sync_runs():
    cutoff = timezone.now() - timedelta(days=RUN_RETENTION_DAYS)
    deleted, _ = PluginSyncRun.all_objects.filter(started_at__lt=cutoff).delete()
    return deleted
