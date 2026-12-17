# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The sync scheduler (beat), the per-link lock (heartbeat, recovery after a worker restart) and the run purge."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from plane.db.models import InstancePlugin, PluginSyncRun, ProjectPluginLink, WorkspacePlugin
from plane.plugins import tasks
from plane.plugins.importer.engine import SyncInterrupted
from plane.tests.automation_helpers import make_project

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture
def env(workspace, create_user):
    cache.clear()
    InstancePlugin.objects.create(plugin_id="example", is_enabled=True)
    WorkspacePlugin.objects.create(workspace=workspace, plugin_id="example", is_enabled=True, settings={})
    project = make_project(workspace, create_user, "EX")
    other = make_project(workspace, create_user, "OPS")
    third = make_project(workspace, create_user, "WEB")
    now = timezone.now()
    due = ProjectPluginLink.objects.create(
        workspace=workspace, project=project, plugin_id="example", next_sync_at=now - timedelta(minutes=1)
    )
    later = ProjectPluginLink.objects.create(
        workspace=workspace, project=other, plugin_id="example", next_sync_at=now + timedelta(minutes=10)
    )
    paused = ProjectPluginLink.objects.create(
        workspace=workspace, project=third, plugin_id="example", next_sync_at=None, is_enabled=False
    )
    yield {"workspace": workspace, "due": due, "later": later, "paused": paused}
    cache.clear()


def test_scheduler_queues_due_links_once(env):
    with patch.object(tasks.sync_project_plugin, "delay") as delay:
        assert tasks.schedule_plugin_syncs() == 1
        delay.assert_called_once_with(str(env["due"].id), PluginSyncRun.TRIGGER_SCHEDULED)
        env["due"].refresh_from_db()
        assert env["due"].next_sync_at > timezone.now() + timedelta(minutes=14)
        # pushed forward: the next tick does not queue it again
        assert tasks.schedule_plugin_syncs() == 0


def test_scheduler_skips_disabled_plugins_and_locked_links(env):
    with patch.object(tasks.sync_project_plugin, "delay") as delay:
        WorkspacePlugin.objects.update(is_enabled=False)
        assert tasks.schedule_plugin_syncs() == 0
        WorkspacePlugin.objects.update(is_enabled=True)
        InstancePlugin.objects.update(is_enabled=False)
        assert tasks.schedule_plugin_syncs() == 0
        InstancePlugin.objects.update(is_enabled=True)
        assert tasks.acquire_lock(env["due"].id)
        assert tasks.schedule_plugin_syncs() == 0
        tasks.release_lock(env["due"].id)
        assert tasks.schedule_plugin_syncs() == 1
    assert delay.call_count == 1


def test_a_link_never_syncs_twice_at_once(env):
    assert tasks.acquire_lock(env["due"].id)
    with patch("plane.plugins.importer.engine.sync_link") as sync_link:
        assert tasks.sync_project_plugin(str(env["due"].id)) is None
        sync_link.assert_not_called()
    tasks.release_lock(env["due"].id)

    with patch("plane.plugins.importer.engine.sync_link") as sync_link:
        sync_link.return_value.id = "run-id"
        assert tasks.sync_project_plugin(str(env["due"].id), PluginSyncRun.TRIGGER_MANUAL) == "run-id"
        sync_link.assert_called_once()
        assert sync_link.call_args.kwargs["trigger"] == PluginSyncRun.TRIGGER_MANUAL
        # the engine extends the lock while it works
        assert callable(sync_link.call_args.kwargs["heartbeat"])
    # released after the run
    assert not tasks.is_locked(env["due"].id)


def test_lock_is_released_when_the_sync_crashes(env):
    with patch("plane.plugins.importer.engine.sync_link", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError):
            tasks.sync_project_plugin(str(env["due"].id))
    assert not tasks.is_locked(env["due"].id)


def test_paused_or_missing_links_are_not_synced(env):
    with patch("plane.plugins.importer.engine.sync_link") as sync_link:
        assert tasks.sync_project_plugin(str(env["paused"].id)) is None
        assert tasks.sync_project_plugin("00000000-0000-0000-0000-000000000000") is None
        sync_link.assert_not_called()


def test_old_runs_are_purged(env):
    now = timezone.now()
    for days in (1, 29, 31, 60):
        PluginSyncRun.objects.create(
            link=env["due"],
            workspace=env["workspace"],
            project=env["due"].project,
            plugin_id="example",
            started_at=now - timedelta(days=days),
            status=PluginSyncRun.STATUS_SUCCESS,
        )
    assert tasks.purge_plugin_sync_runs() == 2
    assert PluginSyncRun.objects.count() == 2


# ----------------------------------------------------------------------------------------------------------
# Worker restarts
# ----------------------------------------------------------------------------------------------------------


def running_run(env, link=None):
    link = link or env["due"]
    ProjectPluginLink.objects.filter(pk=link.pk).update(
        status=ProjectPluginLink.STATUS_SYNCING, next_sync_at=timezone.now() + timedelta(minutes=15)
    )
    return PluginSyncRun.objects.create(
        link=link,
        workspace=env["workspace"],
        project=link.project,
        plugin_id="example",
        started_at=timezone.now() - timedelta(minutes=20),
        status=PluginSyncRun.STATUS_RUNNING,
    )


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_the_lock_of_a_dead_worker_expires_within_minutes(env):
    assert tasks.LOCK_TIMEOUT_SECONDS <= 10 * 60
    lock = tasks.SyncLock(env["due"].id)
    assert lock.acquire()
    assert 0 < cache.ttl(tasks.lock_key(env["due"].id)) <= tasks.LOCK_TIMEOUT_SECONDS
    # a second run of the link can't take it
    assert not tasks.SyncLock(env["due"].id).acquire()
    lock.release()
    assert not tasks.is_locked(env["due"].id)


def test_heartbeat_extends_the_lock_at_most_every_30_seconds(env):
    clock = Clock()
    lock = tasks.SyncLock(env["due"].id, clock=clock)
    assert lock.acquire()
    key = tasks.lock_key(env["due"].id)
    cache.touch(key, 10)
    clock.now += tasks.HEARTBEAT_SECONDS - 1
    lock.heartbeat()
    assert cache.ttl(key) <= 10  # throttled: not extended yet
    clock.now += 1
    lock.heartbeat()
    assert cache.ttl(key) > tasks.LOCK_TIMEOUT_SECONDS - 5


def test_heartbeat_takes_an_expired_lock_back_while_it_is_free(env):
    clock = Clock()
    lock = tasks.SyncLock(env["due"].id, clock=clock)
    assert lock.acquire()
    cache.delete(tasks.lock_key(env["due"].id))  # expired while a request hung
    clock.now += tasks.HEARTBEAT_SECONDS
    lock.heartbeat()
    assert cache.get(tasks.lock_key(env["due"].id)) == lock.token


def test_heartbeat_stops_a_run_another_run_took_over_and_leaves_its_lock(env):
    clock = Clock()
    stalled = tasks.SyncLock(env["due"].id, clock=clock)
    assert stalled.acquire()
    cache.delete(tasks.lock_key(env["due"].id))
    other = tasks.SyncLock(env["due"].id)
    assert other.acquire()
    clock.now += tasks.HEARTBEAT_SECONDS
    with pytest.raises(SyncInterrupted):
        stalled.heartbeat()
    stalled.release()
    assert cache.get(tasks.lock_key(env["due"].id)) == other.token


def test_scheduler_closes_the_run_of_a_dead_worker_and_queues_the_link_again(env):
    run = running_run(env)
    with patch.object(tasks.sync_project_plugin, "delay") as delay:
        assert tasks.schedule_plugin_syncs() == 1
    delay.assert_called_once_with(str(env["due"].id), PluginSyncRun.TRIGGER_SCHEDULED)
    run.refresh_from_db()
    assert run.status == PluginSyncRun.STATUS_ERROR
    assert run.finished_at is not None
    assert run.errors == [{"external_id": None, "message": tasks.INTERRUPTED_MESSAGE}]
    env["due"].refresh_from_db()
    assert env["due"].status == ProjectPluginLink.STATUS_ERROR
    assert env["due"].last_error == tasks.INTERRUPTED_MESSAGE
    # queued again: pushed forward like any queued link
    assert env["due"].next_sync_at > timezone.now()


def test_scheduler_closes_dead_runs_of_links_that_are_not_due(env):
    run = running_run(env, env["later"])
    with patch.object(tasks.sync_project_plugin, "delay") as delay:
        tasks.schedule_plugin_syncs()
    assert str(env["later"].id) in [c.args[0] for c in delay.call_args_list]
    run.refresh_from_db()
    assert run.status == PluginSyncRun.STATUS_ERROR


def test_scheduler_leaves_a_live_run_alone(env):
    run = running_run(env)
    assert tasks.acquire_lock(env["due"].id)
    with patch.object(tasks.sync_project_plugin, "delay") as delay:
        assert tasks.schedule_plugin_syncs() == 0
    delay.assert_not_called()
    run.refresh_from_db()
    assert run.status == PluginSyncRun.STATUS_RUNNING
    env["due"].refresh_from_db()
    assert env["due"].status == ProjectPluginLink.STATUS_SYNCING


def test_a_finished_run_keeps_its_result(env):
    run = running_run(env)
    PluginSyncRun.objects.filter(pk=run.pk).update(status=PluginSyncRun.STATUS_SUCCESS)
    ProjectPluginLink.objects.filter(pk=env["due"].pk).update(status=ProjectPluginLink.STATUS_SUCCESS)
    assert tasks.close_interrupted_runs() == 0
    run.refresh_from_db()
    assert run.status == PluginSyncRun.STATUS_SUCCESS


def test_a_link_left_syncing_without_a_run_is_reset(env):
    ProjectPluginLink.objects.filter(pk=env["due"].pk).update(status=ProjectPluginLink.STATUS_SYNCING)
    tasks.close_interrupted_runs()
    env["due"].refresh_from_db()
    assert env["due"].status == ProjectPluginLink.STATUS_ERROR


def test_sync_now_closes_leftover_runs_of_its_link(env):
    run = running_run(env)
    with patch("plane.plugins.importer.engine.sync_link") as sync_link:
        sync_link.return_value.id = "run-id"
        assert tasks.sync_project_plugin(str(env["due"].id), PluginSyncRun.TRIGGER_MANUAL) == "run-id"
    run.refresh_from_db()
    assert run.status == PluginSyncRun.STATUS_ERROR
    assert run.errors[-1]["message"] == tasks.INTERRUPTED_MESSAGE
    assert not tasks.is_locked(env["due"].id)
