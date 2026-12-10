# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The example importer. Its "service" is the ``data`` project setting (a JSON document)::

    {
      "statuses": [{"id": "1", "name": "To Do", "category": "unstarted"}, ...],
      "items": [
        {"id": "10", "key": "EX-1", "title": "...", "updated_at": "2026-01-01T10:00:00Z", "status_id": "1",
         "status_name": "To Do", "priority": "high", "assignees": ["a@x.com"], "reporter": "b@x.com",
         "labels": ["bug"], "parent": "11", "epic": "12", "is_epic": false,
         "sprint": {"id": "s1", "name": "Sprint 1", "start": "2026-01-01", "end": "2026-01-14"},
         "start_date": "2026-01-02", "due_date": "2026-01-10", "description_html": "<p>...</p>",
         "comments": [{"id": "c1", "author_email": "a@x.com", "author_name": "A", "body_html": "<p>hi</p>"}],
         "attachments": [{"id": "f1", "filename": "a.txt", "mime": "text/plain", "content": "hello", "size": 5}],
         "deleted": false}
      ],
      "existing_ids": ["10", "11"]   (optional: list_external_ids(); missing = unknown)
    }

``fetch_changes`` returns the items updated after the cursor's ``since`` (all on the first run), ``page_size`` at
a time (cursor ``offset``), like a real incremental API. ``fetch_items`` returns the items with the given ids (the
retry of failed items).
"""

# Python imports
import json
from datetime import datetime

# Module imports
from plane.plugins.base import PluginAuthError, PluginError
from plane.plugins.importer import (
    ChangeBatch,
    ExternalAttachment,
    ExternalComment,
    ExternalItem,
    ExternalSprint,
    ExternalStatus,
    Importer,
)


def parse_data(raw):
    if not raw:
        return {"items": [], "statuses": []}
    if isinstance(raw, dict):
        data = raw
    else:
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            raise ValueError("The data is not valid JSON.")
    if not isinstance(data, dict) or not isinstance(data.get("items", []), list):
        raise ValueError('The data must be an object with an "items" list.')
    return data


def _dt(value):
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _attachment(raw):
    content = raw.get("content", "")

    def download():
        if raw.get("fail_download"):
            raise PluginError("HTTP 500")
        return content.encode() if isinstance(content, str) else bytes(content)

    return ExternalAttachment(
        external_id=str(raw["id"]),
        filename=raw.get("filename") or "file",
        size=int(raw.get("size") or len(str(content))),
        mime_type=raw.get("mime") or "text/plain",
        download=download,
    )


def to_item(raw):
    sprint = raw.get("sprint")
    return ExternalItem(
        external_id=str(raw["id"]),
        key=raw.get("key", ""),
        url=raw.get("url") or f"https://example.com/browse/{raw.get('key') or raw['id']}",
        title=raw.get("title", ""),
        description_html=raw.get("description_html", ""),
        status_id=str(raw.get("status_id") or ""),
        status_name=raw.get("status_name", ""),
        status_category=raw.get("status_category", ""),
        priority=raw.get("priority", "none"),
        assignee_emails=list(raw.get("assignees") or []),
        reporter_email=raw.get("reporter", ""),
        reporter_name=raw.get("reporter_name", ""),
        labels=list(raw.get("labels") or []),
        parent_external_id=str(raw["parent"]) if raw.get("parent") else None,
        epic_external_id=str(raw["epic"]) if raw.get("epic") else None,
        is_epic=bool(raw.get("is_epic")),
        sprint=ExternalSprint(
            external_id=str(sprint["id"]),
            name=sprint.get("name", ""),
            start_date=sprint.get("start"),
            end_date=sprint.get("end"),
            state=sprint.get("state", ""),
        )
        if sprint
        else None,
        created_at=_dt(raw.get("created_at")),
        updated_at=_dt(raw.get("updated_at")),
        start_date=raw.get("start_date"),
        due_date=raw.get("due_date"),
        comments=[
            ExternalComment(
                external_id=str(c["id"]),
                body_html=c.get("body_html", ""),
                author_email=c.get("author_email", ""),
                author_name=c.get("author_name", ""),
                created_at=_dt(c.get("created_at")),
            )
            for c in raw.get("comments") or []
        ],
        attachments=[_attachment(a) for a in raw.get("attachments") or []],
        is_deleted=bool(raw.get("deleted")),
        warnings=list(raw.get("warnings") or []),
    )


class ExampleImporter(Importer):
    def _check_token(self):
        if self.workspace_settings.get("api_token") == "expired":
            raise PluginAuthError("The token has expired.")

    @property
    def data(self):
        return parse_data(self.project_settings.get("data"))

    def fetch_changes(self, cursor):
        self._check_token()
        since = cursor.get("since") or ""
        offset = int(cursor.get("offset") or 0)
        page_size = int(self.project_settings.get("page_size") or 50)
        items = [i for i in self.data.get("items", []) if not since or (i.get("updated_at") or "") > since]
        items.sort(key=lambda i: (i.get("updated_at") or "", str(i["id"])))
        page = items[offset : offset + page_size]
        if offset + page_size < len(items):
            return ChangeBatch(
                items=[to_item(i) for i in page], cursor={"since": since, "offset": offset + page_size}, has_more=True
            )
        newest = max([since] + [i.get("updated_at") or "" for i in items])
        return ChangeBatch(items=[to_item(i) for i in page], cursor={"since": newest}, has_more=False)

    def fetch_items(self, external_ids):
        self._check_token()
        wanted = {str(i) for i in external_ids}
        return [to_item(i) for i in self.data.get("items", []) if str(i["id"]) in wanted]

    def list_statuses(self):
        self._check_token()
        return [
            ExternalStatus(external_id=str(s["id"]), name=s.get("name", ""), category=s.get("category", ""))
            for s in self.data.get("statuses", [])
        ]

    def list_external_ids(self):
        ids = self.data.get("existing_ids")
        return None if ids is None else {str(i) for i in ids}
