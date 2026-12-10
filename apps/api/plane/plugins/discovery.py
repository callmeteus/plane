# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which plugin packages are installed. Used by the settings, so it only looks at the file system.

A plugin is a sub-package of ``plane.plugins`` with an ``apps.py`` and a ``plugin.py`` (``importer`` and other
framework packages have no ``plugin.py``, so they are not plugins). ``PLANE_PLUGINS`` (comma separated ids, or ``*``
/ unset for every bundled plugin) picks which ones are installed.
"""

# Python imports
import os
import re

PLUGINS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def bundled_plugin_ids():
    """Every plugin package shipped in ``plane/plugins/``, sorted."""
    ids = []
    for name in sorted(os.listdir(PLUGINS_DIR)):
        path = os.path.join(PLUGINS_DIR, name)
        if (
            PLUGIN_ID_RE.match(name)
            and os.path.isdir(path)
            and os.path.isfile(os.path.join(path, "plugin.py"))
            and os.path.isfile(os.path.join(path, "apps.py"))
        ):
            ids.append(name)
    return ids


def enabled_plugin_ids(env_value=None):
    """The plugins to install: ``env_value`` (``PLANE_PLUGINS``) ids that exist, or every bundled one."""
    bundled = bundled_plugin_ids()
    raw = (env_value or "").strip()
    if not raw or raw == "*":
        return bundled
    wanted = [part.strip() for part in raw.split(",") if part.strip()]
    return [plugin_id for plugin_id in wanted if plugin_id in bundled]


def plugin_app(plugin_id):
    return f"plane.plugins.{plugin_id}"


def plugin_task_modules(plugin_ids):
    """``plane.plugins.<id>.tasks`` for the plugins that have a ``tasks.py`` (the worker must import them)."""
    return [
        f"plane.plugins.{plugin_id}.tasks"
        for plugin_id in plugin_ids
        if os.path.isfile(os.path.join(PLUGINS_DIR, plugin_id, "tasks.py"))
    ]
