# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin discovery (settings), the registry, manifests and the Celery registration of plugin tasks."""

import importlib

import pytest
from django.conf import settings
from django.test import override_settings

from plane.celery import app
from plane.plugins import discovery
from plane.plugins.base import KIND_SECRET, KIND_STATUS_MAP, Plugin, PluginContext, SettingField
from plane.plugins.registry import (
    PluginLoadError,
    all_plugins,
    check_plugin,
    get_plugin,
    reset_registry,
)

pytestmark = pytest.mark.unit


def test_bundled_plugins_are_packages_with_plugin_and_apps_modules():
    bundled = discovery.bundled_plugin_ids()
    assert "example" in bundled
    # framework packages are not plugins
    assert "importer" not in bundled


def test_plane_plugins_env_picks_plugins():
    assert discovery.enabled_plugin_ids(None) == discovery.bundled_plugin_ids()
    assert discovery.enabled_plugin_ids("*") == discovery.bundled_plugin_ids()
    assert discovery.enabled_plugin_ids("example, nope") == ["example"]
    assert discovery.enabled_plugin_ids("nope") == []


def test_installed_plugins_are_django_apps():
    for plugin_id in settings.PLANE_PLUGINS:
        assert f"plane.plugins.{plugin_id}" in settings.INSTALLED_APPS


def test_every_plugin_tasks_module_is_imported_by_the_worker():
    """The worker only registers tasks from CELERY_IMPORTS (PR #52): each installed plugin's tasks.py and the
    framework's scheduler must be there, importable, and their tasks registered."""
    imported = set(settings.CELERY_IMPORTS)
    assert "plane.plugins.tasks" in imported
    assert "plane.plugins.example.tasks" in imported
    for module_name in discovery.plugin_task_modules(settings.PLANE_PLUGINS):
        assert module_name in imported
    for module_name in [m for m in imported if m.startswith("plane.plugins.")]:
        importlib.import_module(module_name)
    app.loader.import_default_modules()
    for name in (
        "plane.plugins.tasks.schedule_plugin_syncs",
        "plane.plugins.tasks.sync_project_plugin",
        "plane.plugins.tasks.purge_plugin_sync_runs",
        "plane.plugins.example.tasks.example_ping",
    ):
        assert name in app.tasks, f"{name} is not registered"


def test_plugin_beat_entries_point_at_registered_modules():
    beat_tasks = {entry["task"] for entry in app.conf.beat_schedule.values()}
    assert "plane.plugins.tasks.schedule_plugin_syncs" in beat_tasks
    assert "plane.plugins.tasks.purge_plugin_sync_runs" in beat_tasks
    for task in beat_tasks:
        assert task.rsplit(".", 1)[0] in settings.CELERY_IMPORTS


def test_registry_loads_the_example_plugin():
    reset_registry()
    plugin = get_plugin("example")
    assert plugin is not None and plugin.id == "example" and plugin.is_importer
    assert get_plugin("nope") is None
    assert plugin in all_plugins()


@override_settings(DEBUG=False, PLANE_PLUGINS_SHOW_HIDDEN=False)
def test_hidden_plugins_are_left_out_outside_debug():
    assert get_plugin("example") is None
    assert all(p.id != "example" for p in all_plugins())
    assert get_plugin("example", include_hidden=True) is not None


@override_settings(DEBUG=False, PLANE_PLUGINS_SHOW_HIDDEN=True)
def test_hidden_plugins_can_be_shown():
    assert get_plugin("example") is not None


def test_importer_manifest_gets_the_link_fields():
    manifest = get_plugin("example").manifest()
    keys = [f["key"] for f in manifest["project_settings_schema"]]
    assert keys[:3] == ["board", "data", "page_size"]
    assert {"status_map", "epic_mode", "archive_deleted", "sync_interval_minutes"} <= set(keys)
    board = manifest["project_settings_schema"][0]
    assert board["options_source"] == "boards"
    assert manifest["capabilities"] == ["importer"]


class _Broken(Plugin):
    id = "broken"
    name = "Broken"


def test_check_plugin_rejects_inconsistent_manifests():
    check_plugin(_Broken(), "broken")
    with pytest.raises(PluginLoadError):
        check_plugin(_Broken(), "other")

    class NoImporter(_Broken):
        capabilities = ("importer",)

    with pytest.raises(PluginLoadError):
        check_plugin(NoImporter(), "broken")

    class UnknownCapability(_Broken):
        capabilities = ("teleport",)

    with pytest.raises(PluginLoadError):
        check_plugin(UnknownCapability(), "broken")

    class DuplicatedKey(_Broken):
        workspace_settings_schema = [SettingField("a", KIND_SECRET, "A"), SettingField("a", KIND_SECRET, "A")]

    with pytest.raises(PluginLoadError):
        check_plugin(DuplicatedKey(), "broken")

    class StatusMapInWorkspace(_Broken):
        workspace_settings_schema = [SettingField("m", KIND_STATUS_MAP, "M")]

    with pytest.raises(PluginLoadError):
        check_plugin(StatusMapInWorkspace(), "broken")

    class StatusMapInInstance(_Broken):
        instance_settings_schema = [SettingField("m", KIND_STATUS_MAP, "M")]

    with pytest.raises(PluginLoadError):
        check_plugin(StatusMapInInstance(), "broken")

    class DynamicOptionsInInstance(_Broken):
        instance_settings_schema = [SettingField("s", "select", "S", options_source="things")]

    with pytest.raises(PluginLoadError):
        check_plugin(DynamicOptionsInInstance(), "broken")

    class UnknownDependency(_Broken):
        project_settings_schema = [SettingField("board", "select", "Board", depends_on=("site",))]

    with pytest.raises(PluginLoadError):
        check_plugin(UnknownDependency(), "broken")


def test_importer_manifest_gets_the_instance_options():
    manifest = get_plugin("example").manifest()
    fields = {f["key"]: f for f in manifest["instance_settings_schema"]}
    assert list(fields)[0] == "instance_token" and fields["instance_token"]["kind"] == "secret"
    assert fields["default_sync_interval_minutes"]["default"] == 15
    assert fields["default_sync_interval_minutes"]["min_value"] == 5
    assert fields["import_attachments"]["default"] is True and fields["import_comments"]["default"] is True
    assert (fields["max_attachment_size_mb"]["default"], fields["max_attachment_size_mb"]["max_value"]) == (25, 100)
    assert manifest["imports"]
    # the link's interval has no default of its own: empty means the instance default
    link_interval = next(f for f in manifest["project_settings_schema"] if f["key"] == "sync_interval_minutes")
    assert link_interval["default"] is None


def test_plugins_without_the_importer_capability_get_no_instance_options():
    assert _Broken().manifest()["instance_settings_schema"] == []


def test_context_setting_precedence():
    context = PluginContext(
        plugin=None,
        workspace=None,
        workspace_settings={"a": "workspace", "b": "workspace", "c": ""},
        project_settings={"a": "project", "c": None},
        instance_settings={"a": "instance", "b": "instance", "c": "instance", "d": False},
    )
    assert context.setting("a") == "project"
    assert context.setting("b") == "workspace"
    assert context.setting("c") == "instance"  # empty values fall through
    assert context.setting("d") is False  # False is a value
    assert context.setting("e", 7) == 7
    assert PluginContext(plugin=None, workspace=None, workspace_settings={}).instance_settings == {}
