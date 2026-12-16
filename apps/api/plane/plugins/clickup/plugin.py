# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ClickUp plugin's manifest.

Workspace settings (one credential per workspace): ``api_token`` (a personal API token, ``pk_...``) and ``team_id``
(the ClickUp Workspace, called "team" in API v2; optional when the token sees only one). Project link: ``space_id``
→ ``list_id`` (the List to import; a ClickUp board is a view of a List), ``include_closed`` and
``sprint_folder_id`` (Sprints ClickApp: sprint Lists → cycles). See :mod:`plane.plugins.clickup.importer`.
"""

# Python imports
import re

# Module imports
from plane.plugins.base import (
    CAPABILITY_IMPORTER,
    KIND_BOOLEAN,
    KIND_SECRET,
    KIND_SELECT,
    Option,
    Plugin,
    PluginValidationError,
    SettingField,
)

from .client import ClickUpClient, resolve_team_id
from .importer import ClickUpImporter

SPRINT_FOLDER_RE = re.compile(r"sprint", re.IGNORECASE)
NO_SPRINT_FOLDER = "none"


def _client(workspace_settings):
    token = str(workspace_settings.get("api_token") or "").strip()
    if not token:
        raise PluginValidationError("Save the ClickUp API token first.", field="api_token")
    return ClickUpClient(token)


def _matches(option, query):
    query = (query or "").strip().lower()
    return not query or query in option.label.lower()


class ClickUpPlugin(Plugin):
    id = "clickup"
    name = "ClickUp"
    description = (
        "Continuously import the tasks of a ClickUp List: statuses, assignees, priorities, tags, comments, "
        "subtasks, sprints and attachments."
    )
    version = "1.0.0"
    icon = "clickup"
    capabilities = (CAPABILITY_IMPORTER,)
    importer_class = ClickUpImporter
    external_name = "task"
    imports = (
        "Tasks (name, description, priority, tags as labels, start and due dates)",
        "Statuses, mapped to project states",
        "Assignees, matched by email",
        "Comments and their replies",
        "Attachments",
        "Subtasks as sub-work items",
        "Sprints (Sprint Folder Lists) as cycles",
    )

    workspace_settings_schema = [
        SettingField(
            key="api_token",
            kind=KIND_SECRET,
            label="API token",
            required=True,
            placeholder="pk_…",
            hint="A personal API token: in ClickUp, open Settings → Apps → API Token and generate or copy it. "
            "The import sees what this ClickUp user sees.",
        ),
        SettingField(
            key="team_id",
            kind=KIND_SELECT,
            label="ClickUp Workspace",
            options_source="teams",
            hint="Save the token first, then pick the Workspace. Left empty, the only Workspace the token sees is "
            "used.",
        ),
    ]
    project_settings_schema = [
        SettingField(key="space_id", kind=KIND_SELECT, label="Space", required=True, options_source="spaces"),
        SettingField(
            key="list_id",
            kind=KIND_SELECT,
            label="List",
            required=True,
            options_source="lists",
            depends_on=("space_id",),
            hint="The List to import (a board in ClickUp is a view of a List). Subtasks come along.",
        ),
        SettingField(
            key="include_closed",
            kind=KIND_BOOLEAN,
            label="Import closed tasks",
            default=True,
            hint="Off: tasks already closed at the first import are left out. Tasks closed later are still updated.",
        ),
        SettingField(
            key="sprint_folder_id",
            kind=KIND_SELECT,
            label="Sprint Folder",
            options_source="sprint_folders",
            depends_on=("space_id",),
            hint="With the Sprints ClickApp, each sprint is a List inside a Sprint Folder. Pick it to import "
            "sprints as cycles.",
        ),
    ]

    def validate_workspace_settings(self, context):
        client = _client(context.workspace_settings)
        user = client.me()
        teams = client.teams()
        if not teams:
            raise PluginValidationError("The token can't see any ClickUp Workspace.", field="api_token")
        team_id = str(context.workspace_settings.get("team_id") or "").strip()
        if team_id and team_id not in {str(t.get("id")) for t in teams}:
            raise PluginValidationError("The token can't see this ClickUp Workspace.", field="team_id")
        message = f"Connected as {user.get('username') or user.get('email') or 'ClickUp user'}."
        if not team_id and len(teams) > 1:
            message += " Save, then pick the ClickUp Workspace to import from."
        return message

    def validate_project_settings(self, context):
        settings = context.project_settings
        list_id = str(settings.get("list_id") or "").strip()
        if not list_id:
            raise PluginValidationError("Pick the List to import.", field="list_id")
        client = _client(context.workspace_settings)
        space_id = str(settings.get("space_id") or "").strip()
        clickup_list = client.get_list(list_id)
        if not clickup_list.get("id"):
            raise PluginValidationError("ClickUp did not find this List.", field="list_id")
        if space_id and str((clickup_list.get("space") or {}).get("id") or "") != space_id:
            raise PluginValidationError("This List is not in the selected Space. Pick the List again.", field="list_id")
        folder_id = str(settings.get("sprint_folder_id") or "").strip()
        if folder_id and folder_id != NO_SPRINT_FOLDER:
            folder = client.folder(folder_id)
            if not folder.get("id"):
                raise PluginValidationError("ClickUp did not find this Folder.", field="sprint_folder_id")
            if space_id and str((folder.get("space") or {}).get("id") or "") != space_id:
                raise PluginValidationError(
                    "This Folder is not in the selected Space. Pick it again.", field="sprint_folder_id"
                )

    def list_options(self, source, context, query="", params=None):
        params = params or {}
        if source == "teams":
            options = [
                Option(str(t["id"]), str(t.get("name") or t["id"]))
                for t in _client(context.workspace_settings).teams()
                if t.get("id")
            ]
        elif source == "spaces":
            client = _client(context.workspace_settings)
            team_id = resolve_team_id(client, context.workspace_settings)
            options = [
                Option(str(s["id"]), str(s.get("name") or s["id"])) for s in client.spaces(team_id) if s.get("id")
            ]
        elif source == "lists":
            space_id = str(params.get("space_id") or "").strip()
            if not space_id:
                return []
            options = self._list_options(_client(context.workspace_settings), space_id)
        elif source == "sprint_folders":
            space_id = str(params.get("space_id") or "").strip()
            if not space_id:
                return []
            options = self._sprint_folder_options(_client(context.workspace_settings), space_id)
        else:
            return super().list_options(source, context, query, params)
        return [o for o in options if o.value == NO_SPRINT_FOLDER or _matches(o, query)]

    @staticmethod
    def _list_options(client, space_id):
        def option(clickup_list, folder=None):
            name = str(clickup_list.get("name") or clickup_list["id"])
            count = clickup_list.get("task_count")
            description = f"{count} tasks" if isinstance(count, int) else ""
            label = f"{folder.get('name') or folder.get('id')} / {name}" if folder else name
            return Option(str(clickup_list["id"]), label, description)

        options = [option(item) for item in client.folderless_lists(space_id) if item.get("id")]
        for folder in client.folders(space_id):
            options += [option(item, folder) for item in folder.get("lists") or [] if item.get("id")]
        return options

    @staticmethod
    def _sprint_folder_options(client, space_id):
        """The Space's Folders, the ones named like a Sprint Folder first (the API has no folder type)."""
        folders = [f for f in client.folders(space_id) if f.get("id")]
        folders.sort(key=lambda f: not SPRINT_FOLDER_RE.search(str(f.get("name") or "")))
        return [Option(NO_SPRINT_FOLDER, "None (don't import sprints)")] + [
            Option(str(f["id"]), str(f.get("name") or f["id"])) for f in folders
        ]
