# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The example plugin's manifest. Hidden unless ``DEBUG`` or ``PLANE_PLUGINS_SHOW_HIDDEN=1``.

Instance settings (God Mode): ``instance_token`` (a secret, unused) and the importer options. Workspace settings:
``api_token`` (secret; "invalid" fails the connection test, "expired" fails syncs with an
auth error) and ``base_url``. Project settings: ``board`` (dynamic options from the "boards" source) and
``data`` (JSON describing the items, see :mod:`plane.plugins.example.importer`).
"""

# Module imports
from plane.plugins.base import (
    CAPABILITY_IMPORTER,
    KIND_NUMBER,
    KIND_SECRET,
    KIND_SELECT,
    KIND_TEXT,
    KIND_URL,
    Option,
    Plugin,
    PluginAuthError,
    PluginValidationError,
    SettingField,
)

from .importer import ExampleImporter, parse_data

BOARDS = (
    Option("board-1", "Website", "The marketing website"),
    Option("board-2", "Mobile app", "iOS and Android"),
    Option("board-3", "Backend", "APIs and workers"),
)


class ExamplePlugin(Plugin):
    id = "example"
    name = "Example"
    description = "Imports fake work items described in its settings. For tests and plugin authors."
    version = "1.0.0"
    icon = "example"
    capabilities = (CAPABILITY_IMPORTER,)
    hidden = True
    importer_class = ExampleImporter
    imports = ("Fake work items, comments and attachments described in the link settings",)
    # instance options (God Mode): its own field, plus the importer framework's options
    instance_settings_schema = [
        SettingField(
            key="instance_token",
            kind=KIND_SECRET,
            label="Instance token",
            hint="Shows how secrets are masked in God Mode; not used.",
        ),
    ]
    workspace_settings_schema = [
        SettingField(key="base_url", kind=KIND_URL, label="Server URL", placeholder="https://example.com"),
        SettingField(
            key="api_token",
            kind=KIND_SECRET,
            label="API token",
            hint='Any value works; "invalid" fails the connection test.',
            required=True,
        ),
    ]
    project_settings_schema = [
        SettingField(
            key="board",
            kind=KIND_SELECT,
            label="Board",
            required=True,
            options_source="boards",
        ),
        SettingField(key="data", kind=KIND_TEXT, label="Items (JSON)", hint="See plane/plugins/example/importer.py"),
        SettingField(key="page_size", kind=KIND_NUMBER, label="Page size", default=50, min_value=1, max_value=500),
    ]

    def validate_workspace_settings(self, context):
        token = context.workspace_settings.get("api_token")
        if token == "invalid":
            raise PluginAuthError("The token was rejected.")
        if not token:
            raise PluginValidationError("The API token is required.", field="api_token")
        return "Connected as Example user."

    def validate_project_settings(self, context):
        board = context.project_settings.get("board")
        if board and board not in {o.value for o in BOARDS}:
            raise PluginValidationError("Unknown board.", field="board")
        try:
            parse_data(context.project_settings.get("data"))
        except ValueError as e:
            raise PluginValidationError(str(e), field="data")

    def list_options(self, source, context, query="", params=None):
        if source != "boards":
            return super().list_options(source, context, query, params)
        if context.workspace_settings.get("api_token") == "invalid":
            raise PluginAuthError("The token was rejected.")
        query = (query or "").strip().lower()
        return [o for o in BOARDS if not query or query in o.label.lower()]
