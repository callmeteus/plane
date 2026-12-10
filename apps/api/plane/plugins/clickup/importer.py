# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ClickUp importer: the tasks of one ClickUp List → work items of the linked project.

**Paging and cursor.** ``GET /list/{id}/task`` returns 100 tasks per page (0-based ``page``), ordered by creation
date, with ``date_updated_gt`` for incremental runs. The cursor is ``{"since", "page", "pass_start", "max_seen"}``:
a pass reads every page with the same ``since``; at its end the next ``since`` is the newest ``date_updated`` seen,
but never later than the pass start minus :data:`SAFETY_MS` (clock skew, tasks changed while the pass ran). Tasks
seen twice are skipped by the framework (content hash). With ``include_closed`` off, the first pass leaves closed
tasks out and the next ones read closed tasks too (closing an imported task must reach Plane).

**Statuses.** A status is identified by its lowercased name (ClickUp statuses are unique per List by name, and their
ids differ between the List and the tasks). Status type → Plane group when the status is not mapped: ``open`` →
unstarted, ``custom`` → started, ``done`` / ``closed`` → completed; a name with "backlog" → backlog; a done/closed
name with "cancel", "won't", "rejected", ... → cancelled.

**Sprints.** With the Sprints ClickApp, each sprint is a List inside a Sprint Folder (the List's ``start_date`` /
``due_date`` are the sprint dates) and a task is in a sprint when it is also in that List ("Tasks in Multiple
Lists"). When the link has a ``sprint_folder_id``, a task's sprint is the most recent sprint List among its home List
and ``locations``; as a fallback, the task ids of the :data:`SPRINT_INDEX_LISTS` most recent sprint Lists are listed
once per run.

**Comments and attachments** are read for every task the run receives (a new comment or file changes the task's
``date_updated`` but not its fields): comments with ``GET /task/{id}/comment`` (+ replies), attachments from the task
(``GET /task/{id}`` when the list response doesn't carry them). Both are fetched lazily, while the framework
processes the task, so a failure only fails that task.

**Retries.** A task that failed to import is read again on the next run with ``GET /task/{id}``
(:meth:`ClickUpImporter.fetch_items`) and mapped like a task of the List (same lazy comments and attachments, same
sprint resolution).

**Not imported:** time estimates and sprint points (Plane estimates are per-project point scales, so there's no
safe mapping), custom fields, checklists, watchers. ClickUp has no epics, so ``is_epic`` is never set.
"""

# Python imports
import mimetypes
import re
import time
from datetime import datetime, timezone as dt_timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.conf import settings

# Module imports
from plane.plugins.base import PluginValidationError
from plane.plugins.importer import (
    ChangeBatch,
    ExternalAttachment,
    ExternalComment,
    ExternalItem,
    ExternalSprint,
    ExternalStatus,
    ExternalUser,
    Importer,
)

from .client import COMMENT_PAGE_SIZE, ClickUpClient, resolve_team_id
from .content import comment_to_html, markdown_to_html, text_to_html

SAFETY_MS = 5 * 60 * 1000
SPRINT_INDEX_LISTS = 6
MAX_SPRINT_INDEX_PAGES = 10
MAX_COMMENT_PAGES = 40
MAX_ID_PAGES = 500

STATUS_TYPE_CATEGORIES = {
    "open": "unstarted",
    "unstarted": "unstarted",
    "not_started": "unstarted",
    "custom": "started",
    "active": "started",
    "done": "completed",
    "closed": "completed",
}
BACKLOG_RE = re.compile(r"backlog", re.IGNORECASE)
CANCELLED_RE = re.compile(
    r"cancel|won'?t|wontfix|reject|declin|abandon|discard|duplicat|not (?:doing|planned)", re.IGNORECASE
)
PRIORITIES = {"urgent": "urgent", "high": "high", "normal": "medium", "low": "low"}


def status_category(name, kind):
    """The Plane state group of a ClickUp status (``name`` + ``type``)."""
    name = name or ""
    kind = (kind or "").strip().lower()
    if kind in ("done", "closed"):
        return "cancelled" if CANCELLED_RE.search(name) else "completed"
    if BACKLOG_RE.search(name):
        return "backlog"
    return STATUS_TYPE_CATEGORIES.get(kind, "")


def map_priority(priority):
    """ClickUp ``priority`` ({"priority": "urgent" | "high" | "normal" | "low"} or null) → Plane priority."""
    if not isinstance(priority, dict):
        return "none"
    return PRIORITIES.get(str(priority.get("priority") or "").strip().lower(), "none")


def ms(value):
    """A ClickUp timestamp (ms since the epoch, as a string or a number) as an int, or None."""
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def to_datetime(value):
    stamp = ms(value)
    return datetime.fromtimestamp(stamp / 1000, tz=dt_timezone.utc) if stamp is not None else None


class _Lazy:
    """A list computed on first use (comments / attachments are only read when the framework processes the task)."""

    def __init__(self, load):
        self._load = load
        self._items = None

    def _get(self):
        if self._items is None:
            self._items = list(self._load() or [])
        return self._items

    def __iter__(self):
        return iter(self._get())

    def __len__(self):
        return len(self._get())

    def __bool__(self):
        return bool(self._get())


class ClickUpImporter(Importer):
    def __init__(self, context, client=None, clock=None):
        super().__init__(context)
        self.client = client or ClickUpClient(self.workspace_settings.get("api_token"))
        self.clock = clock or time.time
        self.list_id = str(self.project_settings.get("list_id") or "").strip()
        include_closed = self.project_settings.get("include_closed", True)
        self.include_closed = include_closed is not False and include_closed != "false"
        self.sprint_folder_id = str(self.project_settings.get("sprint_folder_id") or "").strip()
        if self.sprint_folder_id == "none":  # the "None" choice of the select
            self.sprint_folder_id = ""
        project = getattr(context, "project", None)
        try:
            self.tz = ZoneInfo(getattr(project, "timezone", None) or "UTC")
        except (ZoneInfoNotFoundError, ValueError):
            self.tz = dt_timezone.utc
        self._sprints = None
        self._sprint_index = None

    def _require_list(self):
        if not self.list_id:
            raise PluginValidationError("Pick the ClickUp List to import.", field="list_id")

    def now_ms(self):
        return int(self.clock() * 1000)

    # ------------------------------------------------------------------------------------------------------
    # Changes
    # ------------------------------------------------------------------------------------------------------

    def fetch_changes(self, cursor):
        self._require_list()
        since = ms(cursor.get("since"))
        page = int(cursor.get("page") or 0)
        pass_start = ms(cursor.get("pass_start")) or self.now_ms()
        max_seen = ms(cursor.get("max_seen"))
        # once the first pass is done, closed tasks are always read: closing a task must reach Plane
        include_closed = self.include_closed or since is not None
        tasks, last_page = self.client.tasks(self.list_id, page, include_closed=include_closed, updated_after=since)
        items = []
        for task in tasks:
            if not task.get("id"):
                continue
            items.append(self.to_item(task))
            updated = ms(task.get("date_updated"))
            if updated is not None and (max_seen is None or updated > max_seen):
                max_seen = updated
        if not last_page:
            return ChangeBatch(
                items=items,
                cursor={"since": since, "page": page + 1, "pass_start": pass_start, "max_seen": max_seen},
                has_more=True,
            )
        next_since = since
        if not include_closed:
            # first pass without closed tasks: start from the pass start, so tasks closed before it stay out
            next_since = pass_start - SAFETY_MS
        elif max_seen is not None:
            next_since = min(max_seen, pass_start - SAFETY_MS)
            if since is not None:
                next_since = max(next_since, since)
        return ChangeBatch(items=items, cursor={"since": next_since}, has_more=False)

    def fetch_items(self, external_ids):
        """The tasks to retry, one ``GET /task/{id}`` each (the client waits for ClickUp's rate limit). Tasks that
        no longer exist or left the linked List are left out (archived ones are returned, as deleted items)."""
        self._require_list()
        items = []
        for task_id in external_ids:
            task = self.client.task_detail(str(task_id))
            if not task or not task.get("id") or not self.in_list(task):
                continue
            items.append(self.to_item(task))
        return items

    def in_list(self, task):
        """Whether ``task`` is in the linked List (its home List or, with Tasks in Multiple Lists, a location)."""
        list_ids = {str((task.get("list") or {}).get("id") or "")}
        list_ids |= {str(location.get("id")) for location in task.get("locations") or [] if isinstance(location, dict)}
        return self.list_id in list_ids

    def to_item(self, task):
        task_id = str(task["id"])
        status = task.get("status") or {}
        status_name = str(status.get("status") or "")
        creator = task.get("creator") or {}
        attachments = task.get("attachments")
        if isinstance(attachments, list):
            attachments = [a for a in (self.to_attachment(raw) for raw in attachments) if a is not None]
        else:
            attachments = _Lazy(lambda: self.fetch_task_attachments(task_id))
        item = ExternalItem(
            external_id=task_id,
            key=str(task.get("custom_id") or task_id),
            url=task.get("url") or f"https://app.clickup.com/t/{task_id}",
            title=str(task.get("name") or ""),
            description_html=self.description_html(task),
            status_id=status_name.strip().lower(),
            status_name=status_name,
            status_category=status_category(status_name, status.get("type")),
            priority=map_priority(task.get("priority")),
            assignee_emails=[a["email"] for a in task.get("assignees") or [] if isinstance(a, dict) and a.get("email")],
            reporter_email=creator.get("email") or "",
            reporter_name=creator.get("username") or "",
            labels=[t["name"] for t in task.get("tags") or [] if isinstance(t, dict) and t.get("name")],
            parent_external_id=str(task["parent"]) if task.get("parent") else None,
            sprint=self.sprint_for(task),
            created_at=to_datetime(task.get("date_created")),
            updated_at=to_datetime(task.get("date_updated")),
            start_date=self.to_date(task.get("start_date")),
            due_date=self.to_date(task.get("due_date")),
            attachments=attachments,
            is_deleted=bool(task.get("archived")),
        )
        item.comments = _Lazy(lambda: self.fetch_comments(item))
        return item

    def to_date(self, value):
        """A ClickUp date (ms) as a day in the project's timezone."""
        moment = to_datetime(value)
        return moment.astimezone(self.tz).date() if moment else None

    @staticmethod
    def description_html(task):
        markdown = task.get("markdown_description")
        if isinstance(markdown, str) and markdown.strip():
            return markdown_to_html(markdown)
        return text_to_html(task.get("text_content") or task.get("description") or "")

    # ------------------------------------------------------------------------------------------------------
    # Sprints
    # ------------------------------------------------------------------------------------------------------

    def sprints(self):
        """Sprint List id → :class:`ExternalSprint` of the link's Sprint Folder (read once per run)."""
        if self._sprints is None:
            self._sprints = {}
            if self.sprint_folder_id:
                folder = self.client.folder(self.sprint_folder_id)
                now = self.now_ms()
                for sprint_list in folder.get("lists") or []:
                    if not sprint_list.get("id"):
                        continue
                    start, end = ms(sprint_list.get("start_date")), ms(sprint_list.get("due_date"))
                    if end is not None and end < now:
                        state = "closed"
                    elif start is not None and start <= now:
                        state = "active"
                    else:
                        state = "future"
                    sprint_id = str(sprint_list["id"])
                    self._sprints[sprint_id] = ExternalSprint(
                        external_id=sprint_id,
                        name=str(sprint_list.get("name") or sprint_id),
                        start_date=to_datetime(start),
                        end_date=to_datetime(end),
                        state=state,
                    )
        return self._sprints

    def sprint_index(self):
        """Task id → sprint List ids, from the task lists of the most recent sprints (fallback for tasks whose
        ``locations`` don't say it)."""
        if self._sprint_index is None:
            self._sprint_index = {}
            recent = sorted(
                self.sprints().values(), key=lambda s: s.start_date or datetime.min.replace(tzinfo=dt_timezone.utc)
            )[-SPRINT_INDEX_LISTS:]
            for sprint in recent:
                for page in range(MAX_SPRINT_INDEX_PAGES):
                    tasks, last_page = self.client.tasks(sprint.external_id, page, include_closed=True, markdown=False)
                    for task in tasks:
                        if task.get("id"):
                            self._sprint_index.setdefault(str(task["id"]), set()).add(sprint.external_id)
                    if last_page:
                        break
        return self._sprint_index

    def sprint_for(self, task):
        sprints = self.sprints()
        if not sprints:
            return None
        list_ids = {str((task.get("list") or {}).get("id") or "")}
        list_ids |= {str(location.get("id")) for location in task.get("locations") or [] if isinstance(location, dict)}
        candidates = [sprints[i] for i in list_ids if i in sprints]
        if not candidates:
            candidates = [sprints[i] for i in self.sprint_index().get(str(task["id"]), ()) if i in sprints]
        if not candidates:
            return None
        oldest = datetime.min.replace(tzinfo=dt_timezone.utc)
        return max(candidates, key=lambda s: (s.start_date or oldest, s.external_id))

    # ------------------------------------------------------------------------------------------------------
    # Comments and attachments
    # ------------------------------------------------------------------------------------------------------

    def fetch_comments(self, item):
        rows, seen = [], set()
        start = start_id = None
        for _ in range(MAX_COMMENT_PAGES):
            # newest first, 25 per call; older ones with start/start_id of the oldest comment read so far
            page = self.client.comments(item.external_id, start=start, start_id=start_id)
            fresh = [c for c in page if c.get("id") and str(c["id"]) not in seen]
            seen.update(str(c["id"]) for c in fresh)
            rows.extend(fresh)
            if len(page) < COMMENT_PAGE_SIZE or not fresh:
                break
            oldest = min(fresh, key=lambda c: ms(c.get("date")) or 0)
            start, start_id = ms(oldest.get("date")), oldest.get("id")
        comments = []
        for row in rows:
            comments.append(self.to_comment(row))
            try:
                replies = int(row.get("reply_count") or 0)
            except (TypeError, ValueError):
                replies = 0
            if replies:
                comments.extend(self.to_comment(reply) for reply in self.client.replies(row["id"]) if reply.get("id"))
        comments.sort(key=lambda c: (c.created_at or datetime.min.replace(tzinfo=dt_timezone.utc), c.external_id))
        return comments

    @staticmethod
    def to_comment(row):
        user = row.get("user") or {}
        return ExternalComment(
            external_id=str(row["id"]),
            body_html=comment_to_html(row),
            author_email=user.get("email") or "",
            author_name=user.get("username") or "",
            created_at=to_datetime(row.get("date")),
        )

    def fetch_task_attachments(self, task_id):
        raw = self.client.task(task_id).get("attachments") or []
        return [a for a in (self.to_attachment(r) for r in raw) if a is not None]

    def fetch_attachments(self, item):
        return self.fetch_task_attachments(item.external_id)

    def to_attachment(self, raw):
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("url"):
            return None
        if raw.get("deleted") or raw.get("is_folder"):
            return None
        filename = str(raw.get("title") or raw.get("name") or f"attachment-{raw['id']}")
        extension = str(raw.get("extension") or "").strip(".")
        if extension and "." not in filename:
            filename = f"{filename}.{extension}"
        mime = raw.get("mimetype") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        try:
            size = int(raw.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        url = raw["url"]
        return ExternalAttachment(
            external_id=str(raw["id"]),
            filename=filename,
            size=size,
            mime_type=mime,
            download=lambda: self.client.download_attachment(url, settings.PLUGIN_ATTACHMENT_MAX_SIZE),
        )

    # ------------------------------------------------------------------------------------------------------
    # Statuses, users, deletions
    # ------------------------------------------------------------------------------------------------------

    def list_statuses(self):
        if not self.list_id:
            return []
        statuses = self.client.get_list(self.list_id).get("statuses") or []
        statuses = sorted(statuses, key=lambda s: ms(s.get("orderindex")) or 0)
        result, seen = [], set()
        for status in statuses:
            name = str(status.get("status") or "")
            key = name.strip().lower()
            if not key or key in seen:
                continue
            seen.add(key)
            result.append(
                ExternalStatus(external_id=key, name=name, category=status_category(name, status.get("type")))
            )
        return result

    def list_users(self):
        team_id = resolve_team_id(self.client, self.workspace_settings)
        team = next((t for t in self.client.teams() if str(t.get("id")) == team_id), {})
        users = []
        for member in team.get("members") or []:
            user = member.get("user") or {}
            if user.get("id"):
                users.append(ExternalUser(str(user["id"]), user.get("email") or "", user.get("username") or ""))
        return users

    def list_external_ids(self):
        """Every task id of the List (closed ones too); None when the List is too large to list in one run."""
        self._require_list()
        ids = set()
        for page in range(MAX_ID_PAGES):
            tasks, last_page = self.client.tasks(self.list_id, page, include_closed=True, markdown=False)
            ids.update(str(t["id"]) for t in tasks if t.get("id"))
            if last_page:
                return ids
        return None
