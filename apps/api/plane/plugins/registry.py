# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The installed plugins (``settings.PLANE_PLUGINS``) and whether they are enabled.

- :func:`get_plugin` / :func:`all_plugins`: the :class:`plane.plugins.base.Plugin` instances (one per plugin,
  loaded from ``plane.plugins.<id>.plugin`` on first use).
- :func:`is_enabled_for_instance` / :func:`is_enabled_for_workspace`: activation (instance admins enable a plugin
  in God Mode, then workspace admins enable and configure it for their workspace).
- :func:`get_instance_settings`: the plugin's instance options (God Mode), decrypted with defaults filled in.
"""

# Python imports
import importlib
import inspect
import re
import threading

# Django imports
from django.conf import settings

# Module imports
from plane.plugins.base import CAPABILITIES, FIELD_KINDS, KIND_STATUS_MAP, Plugin

_lock = threading.Lock()
_plugins = None
KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class PluginLoadError(Exception):
    pass


def _find_plugin_class(module):
    classes = [
        obj
        for _, obj in inspect.getmembers(module, inspect.isclass)
        if issubclass(obj, Plugin) and obj is not Plugin and obj.__module__ == module.__name__
    ]
    if len(classes) != 1:
        raise PluginLoadError(f"{module.__name__} must define exactly one Plugin subclass (found {len(classes)}).")
    return classes[0]


def check_plugin(plugin, plugin_id):
    """Raise :class:`PluginLoadError` when the manifest is inconsistent (run by the loader and the tests)."""
    if plugin.id != plugin_id:
        raise PluginLoadError(f"Plugin id {plugin.id!r} must match its package name {plugin_id!r}.")
    if not plugin.name:
        raise PluginLoadError(f"Plugin {plugin_id} has no name.")
    for capability in plugin.capabilities:
        if capability not in CAPABILITIES:
            raise PluginLoadError(f"Plugin {plugin_id}: unknown capability {capability!r}.")
    if plugin.is_importer and plugin.importer_class is None and type(plugin).get_importer is Plugin.get_importer:
        raise PluginLoadError(f"Plugin {plugin_id} has the importer capability but no importer_class.")
    for scope, schema in (
        ("instance", plugin.get_instance_settings_schema()),
        ("workspace", plugin.get_workspace_settings_schema()),
        ("project", plugin.get_project_settings_schema()),
    ):
        keys = set()
        for field in schema:
            if not KEY_RE.match(field.key) or field.key in keys:
                raise PluginLoadError(f"Plugin {plugin_id}: invalid or duplicated {scope} setting {field.key!r}.")
            keys.add(field.key)
            if field.kind not in FIELD_KINDS or (scope != "project" and field.kind == KIND_STATUS_MAP):
                raise PluginLoadError(f"Plugin {plugin_id}: invalid kind {field.kind!r} for {field.key!r}.")
            if scope == "instance" and field.options_source:
                raise PluginLoadError(f"Plugin {plugin_id}: instance setting {field.key!r} can't use options_source.")
            for dependency in field.depends_on:
                if dependency not in {f.key for f in schema}:
                    raise PluginLoadError(f"Plugin {plugin_id}: {field.key!r} depends on unknown {dependency!r}.")


def _load():
    plugins = {}
    for plugin_id in getattr(settings, "PLANE_PLUGINS", []):
        module = importlib.import_module(f"plane.plugins.{plugin_id}.plugin")
        plugin = _find_plugin_class(module)()
        check_plugin(plugin, plugin_id)
        plugins[plugin_id] = plugin
    return plugins


def _registry():
    global _plugins
    if _plugins is None:
        with _lock:
            if _plugins is None:
                _plugins = _load()
    return _plugins


def reset_registry():
    """Forget the loaded plugins (tests that change ``PLANE_PLUGINS``)."""
    global _plugins
    with _lock:
        _plugins = None


def show_hidden():
    return bool(settings.DEBUG) or bool(getattr(settings, "PLANE_PLUGINS_SHOW_HIDDEN", False))


def all_plugins(include_hidden=None):
    """The installed plugins, sorted by name. Hidden ones only when DEBUG / ``PLANE_PLUGINS_SHOW_HIDDEN``."""
    include_hidden = show_hidden() if include_hidden is None else include_hidden
    plugins = [p for p in _registry().values() if include_hidden or not p.hidden]
    return sorted(plugins, key=lambda p: (p.name.lower(), p.id))


def get_plugin(plugin_id, include_hidden=None):
    """The installed plugin ``plugin_id`` or None."""
    plugin = _registry().get(plugin_id)
    if plugin is None:
        return None
    include_hidden = show_hidden() if include_hidden is None else include_hidden
    if plugin.hidden and not include_hidden:
        return None
    return plugin


# --------------------------------------------------------------------------------------------------------------
# Activation
# --------------------------------------------------------------------------------------------------------------


def instance_enabled_ids():
    from plane.db.models import InstancePlugin

    return set(InstancePlugin.objects.filter(is_enabled=True).values_list("plugin_id", flat=True))


def is_enabled_for_instance(plugin_id):
    from plane.db.models import InstancePlugin

    return (
        get_plugin(plugin_id) is not None
        and InstancePlugin.objects.filter(plugin_id=plugin_id, is_enabled=True).exists()
    )


def is_enabled_for_workspace(plugin_id, workspace_id):
    from plane.db.models import WorkspacePlugin

    return (
        is_enabled_for_instance(plugin_id)
        and WorkspacePlugin.objects.filter(workspace_id=workspace_id, plugin_id=plugin_id, is_enabled=True).exists()
    )


def get_instance_settings(plugin):
    """The instance options of ``plugin`` (``InstancePlugin.settings``): decrypted, schema defaults filled in."""
    from plane.db.models import InstancePlugin
    from plane.plugins.config import decrypt_settings

    row = InstancePlugin.objects.filter(plugin_id=plugin.id).only("settings").first()
    return decrypt_settings(plugin.get_instance_settings_schema(), row.settings if row else {})
