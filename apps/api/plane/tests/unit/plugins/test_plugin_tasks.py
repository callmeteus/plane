# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The sync scheduler (beat), the per-link lock and the run purge."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from plane.db.models import InstancePlugin, PluginSyncRun, ProjectPluginLink, WorkspacePlugin
from plane.plugins import tasks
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
