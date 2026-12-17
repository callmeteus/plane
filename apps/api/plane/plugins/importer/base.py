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
from html import escape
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

# Project link options the framework reads (a plugin lists them in its project settings schema when it supports them)
CREATE_MEMBERS = "create_members"
IMPORT_DEVELOPMENT = "import_development"
CREATE_STATES = "create_states"

# Kinds of ExternalDevelopmentLink (the IssueDevelopmentLink kinds)
DEV_PULL_REQUEST = "pull_request"
DEV_BRANCH = "branch"
DEV_COMMIT = "commit"
DEV_KINDS = (DEV_PULL_REQUEST, DEV_BRANCH, DEV_COMMIT)
# States of a pull request / branch (IssueDevelopmentLink.state)
DEV_STATES = ("open", "draft", "merged", "closed", "active", "deleted")
# ``PluginError.code`` for Importer.fetch_development: only some of the item's links could be read (warning for the
# item, its links are left as they are, the next items are still read)
DEVELOPMENT_PARTIAL = "development_partial"

# Placeholder of an inline image in ``description_html`` / ``body_html`` (see :func:`inline_image_html`)
INLINE_IMAGE_TAG = "plane-import-image"


def inline_image_html(external_id, width=None, height=None):
    """The placeholder of an inline image: the framework replaces it with the uploaded image (an ``image-component``
    of the editor), or with a "[Image: name]" line when the image can't be imported. ``external_id`` is the
    ``external_id`` of one of the item's (or comment's) ``inline_images``; ``width`` / ``height``: pixel size hints.
    It is a block (put it between paragraphs, not inside one)."""
    attrs = f' data-ref="{escape(str(external_id), quote=True)}"'
    for name, value in (("width", width), ("height", height)):
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if 0 < number < 100000:
            attrs += f' data-{name}="{number}"'
    return f"<{INLINE_IMAGE_TAG}{attrs}></{INLINE_IMAGE_TAG}>"


def importer_link_fields():
    """Project link settings every importer gets (appended to the plugin's project schema)."""
    return [
        SettingField(
            key="status_map",
            kind=KIND_STATUS_MAP,
            label="Status mapping",
            hint="Which Plane state each status becomes. Unmapped statuses use the state created for them, else the "
            "state with the same name, else one of the same group, else the project's default state.",
        ),
        SettingField(
            key=CREATE_STATES,
            kind=KIND_BOOLEAN,
            label="Create the source's statuses as states",
            hint="Statuses that are not mapped and have no state with the same name become new states of the same "
            "group, in the board's order. Work items already imported move to them on the next syncs.",
            default=True,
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


def create_members_field():
    """The ``create_members`` link option, for importers that list :attr:`ExternalItem.people`. Only a workspace
    admin can turn it on (the link API keeps it off for project admins who aren't workspace admins)."""
    return SettingField(
        key=CREATE_MEMBERS,
        kind=KIND_BOOLEAN,
        label="Add people as members",
        hint="Assignees, reporters and comment authors whose email is visible become workspace and project members "
        "(a Plane account is created for new emails). Only workspace admins can turn this on.",
        default=True,
    )


def import_development_field():
    """The ``import_development`` link option, for importers that implement :meth:`Importer.fetch_development`."""
    return SettingField(
        key=IMPORT_DEVELOPMENT,
        kind=KIND_BOOLEAN,
        label="Import development",
        hint="Pull requests, branches and commits linked to the issues, shown in the work item's Development panel.",
        default=True,
    )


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
    """A person of the source. With the link option ``create_members``, the people of ``ExternalItem.people`` with a
    visible ``email`` become Plane users and workspace / project members (``is_bot`` and inactive people are
    skipped). ``avatar_url``: an https URL used as the avatar of a user created this way."""

    external_id: str
    email: str = ""
    name: str = ""
    avatar_url: str = ""
    is_bot: bool = False
    is_active: bool = True


@dataclass
class ExternalStatus:
    """A status of the source, listed by :meth:`Importer.list_statuses` for the mapping UI and the link option
    ``create_states``. ``external_id``: the ``status_id`` of the items in this status. ``category``: one of
    :data:`STATUS_CATEGORIES` (the group of the state created for it; used when the status is not mapped and no
    state has its name)."""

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
    """A comment. ``inline_images``: the :class:`ExternalAttachment` of each :func:`inline_image_html` placeholder
    of ``body_html``."""

    external_id: str
    body_html: str
    author_email: str = ""
    author_name: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    inline_images: list = field(default_factory=list)


@dataclass
class ExternalAttachment:
    """A file. ``download()`` returns its bytes (use ``PluginHTTPClient.download(url, max_bytes)``); it is only
    called for new attachments whose ``size`` is within the limit (once per item, even when the file is both an
    attachment and an inline image)."""

    external_id: str
    filename: str
    size: int = 0
    mime_type: str = "application/octet-stream"
    download: Optional[Callable[[], bytes]] = None


@dataclass
class ExternalDevelopmentLink:
    """A pull request, branch or commit linked to an item (shown in the work item's "Development" panel).

    - ``kind``: one of :data:`DEV_KINDS`. ``repository``: ``owner/repo``. ``external_id``: the pull request number,
      the branch name or the commit sha. (kind, repository, external_id) identifies the link on the work item, also
      against links created by the GitHub integration.
    - ``state``: pull requests ``open | draft | merged | closed``, branches ``active | deleted``, commits "".
    - ``provider``: e.g. "GitHub" / "GitLab" / "Bitbucket" (informational, stored in the metadata).
    """

    kind: str
    repository: str
    external_id: str
    url: str = ""
    title: str = ""
    state: str = ""
    author_login: str = ""
    author_avatar_url: str = ""
    occurred_at: Optional[datetime] = None
    provider: str = ""
    metadata: dict = field(default_factory=dict)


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
    - ``inline_images``: the :class:`ExternalAttachment` of each :func:`inline_image_html` placeholder of
      ``description_html`` (stored as description images of the work item).
    - ``people``: the :class:`ExternalUser` seen on the item (assignee, reporter, comment authors), for the link
      option ``create_members``.
    - ``development``: the :class:`ExternalDevelopmentLink` list; None = not fetched with the item (the framework then
      calls :meth:`Importer.fetch_development` when the link option ``import_development`` is on).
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
    inline_images: list = field(default_factory=list)
    people: list = field(default_factory=list)
    development: Optional[list] = None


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

    def fetch_development(self, item: ExternalItem) -> Optional[list]:
        """Optional. The :class:`ExternalDevelopmentLink` list of ``item`` (pull requests, branches and commits) when
        it came without ``development``; called for the items of each page when the link option
        ``import_development`` is on. The list is complete: links imported earlier from this plugin that are missing
        from it are removed. Raise ``PluginError`` when it can't be read (a warning in the run; the links stay as
        they are and the run goes on). None (the default): not supported."""
        return None

    def list_statuses(self) -> list:
        """The :class:`ExternalStatus` list of the linked board/list, in the board's order (status mapping UI; with
        the link option ``create_states``, the framework creates the missing states from it at the start of each
        run)."""
        return []

    def list_users(self) -> list:
        """The :class:`ExternalUser` list (informational; matching is by email)."""
        return []

    def list_external_ids(self) -> Optional[set]:
        """Every item id that still exists in the source, or None when unknown. Used to archive deleted items
        (``archive_deleted``) after a run that reached the end of the changes."""
        return None
