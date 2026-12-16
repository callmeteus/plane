# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What an importer plugin implements (:class:`Importer`) and the normalized objects it returns.

The framework (``plane.plugins.importer.engine``) turns :class:`ExternalItem` objects into work items, comments,
cycles, modules, labels and attachments. Importers only talk to the external service and normalize.
"""

# Python imports
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Iterable, Optional, Union

# Module imports
from plane.plugins.base import KIND_BOOLEAN, KIND_NUMBER, KIND_SELECT, KIND_STATUS_MAP, Option, SettingField

PRIORITIES = ("urgent", "high", "medium", "low", "none")
# Plane state groups an external status category can fall back to
STATUS_CATEGORIES = ("backlog", "unstarted", "started", "completed", "cancelled")

EPIC_MODE_PARENT = "parent"
EPIC_MODE_MODULE = "module"
DEFAULT_SYNC_INTERVAL_MINUTES = 15
MIN_SYNC_INTERVAL_MINUTES = 5
MAX_SYNC_INTERVAL_MINUTES = 24 * 60
DEFAULT_MAX_ATTACHMENT_SIZE_MB = 25
MAX_ATTACHMENT_SIZE_MB = 100


def importer_link_fields():
    """Project link settings every importer gets (appended to the plugin's project schema)."""
    return [
        SettingField(
            key="status_map",
            kind=KIND_STATUS_MAP,
            label="Status mapping",
            hint="Which Plane state each status becomes. Unmapped statuses use the state with the same name, "
            "else one of the same group, else the project's default state.",
        ),
        SettingField(
            key="epic_mode",
            kind=KIND_SELECT,
            label="Epics become",
            hint="Epics are imported as parent work items or as modules.",
            default=EPIC_MODE_PARENT,
            options=(
                Option(EPIC_MODE_PARENT, "Parent work items"),
                Option(EPIC_MODE_MODULE, "Modules"),
            ),
        ),
        SettingField(
            key="archive_deleted",
            kind=KIND_BOOLEAN,
            label="Archive work items deleted in the source",
            default=False,
        ),
        SettingField(
            key="sync_interval_minutes",
            kind=KIND_NUMBER,
            label="Sync every (minutes)",
            hint="Leave empty to use the instance default.",
            min_value=MIN_SYNC_INTERVAL_MINUTES,
            max_value=MAX_SYNC_INTERVAL_MINUTES,
        ),
    ]


def importer_instance_fields():
    """Instance options every importer gets (appended to the plugin's instance schema, set in God Mode)."""
    return [
        SettingField(
            key="default_sync_interval_minutes",
            kind=KIND_NUMBER,
            label="Default sync interval (minutes)",
            hint="How often a project link syncs when it doesn't set its own interval.",
            default=DEFAULT_SYNC_INTERVAL_MINUTES,
            min_value=MIN_SYNC_INTERVAL_MINUTES,
            max_value=MAX_SYNC_INTERVAL_MINUTES,
        ),
        SettingField(
            key="import_comments",
            kind=KIND_BOOLEAN,
            label="Import comments",
            hint="Off: comments are not imported (the ones already imported stay).",
            default=True,
        ),
        SettingField(
            key="import_attachments",
            kind=KIND_BOOLEAN,
            label="Import attachments",
            hint="Off: files are not downloaded (the ones already imported stay).",
            default=True,
        ),
        SettingField(
            key="max_attachment_size_mb",
            kind=KIND_NUMBER,
            label="Largest attachment (MB)",
            hint="Larger files are skipped with a warning in the sync run.",
            default=DEFAULT_MAX_ATTACHMENT_SIZE_MB,
            min_value=1,
            max_value=MAX_ATTACHMENT_SIZE_MB,
        ),
    ]


def _bounded_int(value, default, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return min(max(number, minimum), maximum)


def sync_interval_minutes(context):
    """The sync interval of a project link: its own ``sync_interval_minutes``, else the instance's
    ``default_sync_interval_minutes``, else :data:`DEFAULT_SYNC_INTERVAL_MINUTES` (bounded)."""
    value = (context.project_settings or {}).get("sync_interval_minutes")
    if value is None or value == "":
        value = (context.instance_settings or {}).get("default_sync_interval_minutes")
    return _bounded_int(value, DEFAULT_SYNC_INTERVAL_MINUTES, MIN_SYNC_INTERVAL_MINUTES, MAX_SYNC_INTERVAL_MINUTES)


def attachment_max_bytes(context):
    """The largest attachment to import, in bytes (instance option ``max_attachment_size_mb``, default 25 MB)."""
    megabytes = _bounded_int(
        (context.instance_settings or {}).get("max_attachment_size_mb"),
        DEFAULT_MAX_ATTACHMENT_SIZE_MB,
        1,
        MAX_ATTACHMENT_SIZE_MB,
    )
    return megabytes * 1024 * 1024


def instance_option_enabled(context, key):
    """A boolean instance option (``import_comments`` / ``import_attachments``); on unless set to false."""
    return (context.instance_settings or {}).get(key) is not False


@dataclass
class ExternalUser:
    external_id: str
    email: str = ""
    name: str = ""


@dataclass
class ExternalStatus:
    """A status of the source, listed by :meth:`Importer.list_statuses` for the mapping UI. ``category``: one of
    :data:`STATUS_CATEGORIES` (used when the status is not mapped and no state has its name)."""

    external_id: str
    name: str
    category: str = ""

    def as_dict(self):
        return {"id": self.external_id, "name": self.name, "category": self.category}


@dataclass
class ExternalSprint:
    """A sprint (becomes a cycle). ``state``: e.g. "active" / "closed" / "future" (informational)."""

    external_id: str
    name: str
    start_date: Optional[Union[date, datetime]] = None
    end_date: Optional[Union[date, datetime]] = None
    state: str = ""


@dataclass
class ExternalComment:
    external_id: str
    body_html: str
    author_email: str = ""
    author_name: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass
class ExternalAttachment:
    """A file. ``download()`` returns its bytes (use ``PluginHTTPClient.download(url, max_bytes)``); it is only
    called for new attachments whose ``size`` is within the limit."""

    external_id: str
    filename: str
    size: int = 0
    mime_type: str = "application/octet-stream"
    download: Optional[Callable[[], bytes]] = None


@dataclass
class ExternalItem:
    """One work item of the source, normalized.

    - ``external_id``: stable id (never reused). ``key``: human key (``PROJ-12``). ``url``: link to it.
    - ``status_id`` / ``status_name`` / ``status_category``: mapped with the link's ``status_map``.
    - ``priority``: one of :data:`PRIORITIES` (anything else becomes "none").
    - ``assignee_emails`` / ``reporter_email`` / ``reporter_name``: matched by email to workspace members.
    - ``labels``: names (created in the project when missing).
    - ``parent_external_id``: the parent item (sub-tasks). ``epic_external_id``: the epic it belongs to.
    - ``is_epic``: this item is an epic (a parent work item, or a module with ``epic_mode="module"``).
    - ``sprint``: the current sprint (a cycle).
    - ``comments`` / ``attachments``: None = not fetched with the item; the framework then calls
      :meth:`Importer.fetch_comments` / :meth:`Importer.fetch_attachments` when the item changed.
    - ``is_deleted``: the source reports it deleted (archived when the link's ``archive_deleted`` is on).
    - ``warnings``: messages about the item to show in the run (e.g. an assignee whose email is hidden).
    """

    external_id: str
    title: str
    key: str = ""
    url: str = ""
    description_html: str = ""
    status_id: str = ""
    status_name: str = ""
    status_category: str = ""
    priority: str = "none"
    assignee_emails: list = field(default_factory=list)
    reporter_email: str = ""
    reporter_name: str = ""
    labels: list = field(default_factory=list)
    parent_external_id: Optional[str] = None
    epic_external_id: Optional[str] = None
    is_epic: bool = False
    sprint: Optional[ExternalSprint] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    start_date: Optional[date] = None
    due_date: Optional[date] = None
    estimate: Optional[Any] = None
    comments: Optional[list] = None
    attachments: Optional[list] = None
    is_deleted: bool = False
    warnings: list = field(default_factory=list)


@dataclass
class ChangeBatch:
    """What :meth:`Importer.fetch_changes` returns: the items, the cursor to store, and whether more pages are
    waiting (the framework calls again with the new cursor, up to a limit per run; the next run resumes)."""

    items: Iterable = field(default_factory=list)
    cursor: dict = field(default_factory=dict)
    has_more: bool = False


class Importer:
    """Base class of an importer. One instance per sync run of a project link.

    ``self.context`` (:class:`plane.plugins.base.PluginContext`) has the instance, workspace and project settings
    (decrypted), the workspace and the project. Raise ``PluginAuthError`` on rejected credentials and
    ``PluginError`` on other failures (use ``plane.plugins.http.PluginHTTPClient``, which does that).
    """

    def __init__(self, context):
        self.context = context

    @property
    def workspace_settings(self):
        return self.context.workspace_settings

    @property
    def project_settings(self):
        return self.context.project_settings

    @property
    def instance_settings(self):
        return self.context.instance_settings

    @property
    def attachment_max_bytes(self):
        """The largest attachment the framework imports (pass it to ``PluginHTTPClient.download``)."""
        return attachment_max_bytes(self.context)

    def fetch_changes(self, cursor: dict) -> ChangeBatch:
        """Items created or changed since ``cursor`` (``{}`` on the first run = full import), one page at a time.

        The cursor is opaque to the framework (JSON-serializable dict; keys starting with "_" are reserved). It is
        saved after each page is imported, so an interrupted import resumes. A plain ``(items, cursor)`` tuple is
        accepted too (no more pages)."""
        raise NotImplementedError

    def fetch_items(self, external_ids: list) -> list:
        """Optional. The current :class:`ExternalItem` of each id (at most 100 per call), for the retry of items that
        failed to import in an earlier run. Ids that no longer exist (or are no longer part of the linked board/list)
        are left out; extra items (e.g. an epic an item belongs to) may be returned too.

        Not implemented (the default): a failed item is only imported again when it changes in the source."""
        raise NotImplementedError

    def fetch_comments(self, item: ExternalItem) -> list:
        """The :class:`ExternalComment` list of ``item`` when it came without ``comments``."""
        return []

    def fetch_attachments(self, item: ExternalItem) -> list:
        """The :class:`ExternalAttachment` list of ``item`` when it came without ``attachments``."""
        return []

    def list_statuses(self) -> list:
        """The :class:`ExternalStatus` list of the linked board/list (status mapping UI)."""
        return []

    def list_users(self) -> list:
        """The :class:`ExternalUser` list (informational; matching is by email)."""
        return []

    def list_external_ids(self) -> Optional[set]:
        """Every item id that still exists in the source, or None when unknown. Used to archive deleted items
        (``archive_deleted``) after a run that reached the end of the changes."""
        return None
