# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A fake ClickUp API v2 for the ClickUp plugin tests: ``with FakeClickUp().serve() as api: ...`` patches the plugin
HTTP client's transport, so no request leaves the process."""

# Python imports
import copy
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

# Module imports
from plane.plugins.http import PluginHTTPClient

TOKEN = "pk_test_token"
HOUR = 3600 * 1000
T0 = 1767225600000  # 2026-01-01T00:00:00Z


def response(status_code=200, body=None, headers=None, content=None):
    result = MagicMock()
    result.status_code = status_code
    result.headers = dict(headers or {})
    result.json.return_value = body if body is not None else {}
    result.content = b"{}"
    data = content if content is not None else b""
    result.iter_content.return_value = [data[i : i + 7] for i in range(0, len(data), 7)] if data else []
    return result


def task(task_id, name, created, updated=None, status="to do", status_type="open", **extra):
    data = {
        "id": task_id,
        "custom_id": None,
        "name": name,
        "url": f"https://app.clickup.com/t/{task_id}",
        "status": {"status": status, "type": status_type, "color": "#d3d3d3", "orderindex": 0},
        "date_created": str(created),
        "date_updated": str(updated or created),
        "creator": {"id": 1, "username": "Carol", "email": "carol@nowhere.com"},
        "assignees": [],
        "tags": [],
        "parent": None,
        "priority": None,
        "due_date": None,
        "start_date": None,
        "list": {"id": "L1", "name": "Product"},
        "locations": [],
        "archived": False,
    }
    data.update(extra)
    return data


def no_network(client, method, url, headers, **kwargs):
    raise AssertionError(f"Unexpected request outside FakeClickUp.serve(): {method} {url}")


@contextmanager
def offline():
    """Fail any request made outside :meth:`FakeClickUp.serve` (use as an autouse fixture)."""
    with patch.object(PluginHTTPClient, "_send", new=no_network):
        yield


class FakeClickUp:
    """State of a fake ClickUp Workspace. ``page_size``: tasks per page (patch ``client.PAGE_SIZE`` to match)."""

    def __init__(self, page_size=100):
        self.page_size = page_size
        self.token = TOKEN
        self.requests = []
        self.user = {"id": 1, "username": "jane", "email": "jane@example.com"}
        self.teams = [
            {
                "id": "900",
                "name": "Acme",
                "members": [{"user": {"id": 7, "username": "alice", "email": "alice@example.com"}}],
            }
        ]
        self.spaces = {"900": [{"id": "S1", "name": "Engineering"}, {"id": "S2", "name": "Marketing"}]}
        self.folderless = {"S1": [{"id": "L1", "name": "Product", "task_count": 3}], "S2": []}
        self.folders = {
            "S1": [
                {
                    "id": "F1",
                    "name": "Sprint Folder",
                    "space": {"id": "S1"},
                    "lists": [
                        {
                            "id": "SP1",
                            "name": "Sprint 1 (1/1 - 1/14)",
                            "start_date": str(T0),
                            "due_date": str(T0 + 13 * 24 * HOUR),
                        },
                        {
                            "id": "SP2",
                            "name": "Sprint 2 (1/15 - 1/28)",
                            "start_date": str(T0 + 14 * 24 * HOUR),
                            "due_date": str(T0 + 27 * 24 * HOUR),
                        },
                    ],
                },
                {"id": "F2", "name": "Roadmap", "space": {"id": "S1"}, "lists": [{"id": "L2", "name": "Q1"}]},
            ],
            "S2": [],
        }
        self.list_details = {
            "L1": {
                "id": "L1",
                "name": "Product",
                "space": {"id": "S1"},
                "statuses": [
                    {"status": "in progress", "type": "custom", "orderindex": 1},
                    {"status": "to do", "type": "open", "orderindex": 0},
                    {"status": "complete", "type": "closed", "orderindex": 3},
                    {"status": "won't do", "type": "done", "orderindex": 2},
                ],
            }
        }
        self.tasks = {"L1": [], "SP1": [], "SP2": []}
        self.comments = {}
        self.replies = {}
        self.attachments = {}
        self.files = {}
        self.fail = {}  # path → status code

    # ------------------------------------------------------------------------------------------------------
    def task_page(self, list_id, query):
        page = int(query.get("page", ["0"])[0])
        rows = sorted(self.tasks.get(list_id, []), key=lambda t: (int(t["date_created"]), t["id"]))
        if query.get("include_closed", ["false"])[0] != "true":
            rows = [t for t in rows if t["status"]["type"] != "closed"]
        if query.get("subtasks", ["false"])[0] != "true":
            rows = [t for t in rows if not t.get("parent")]
        if "date_updated_gt" in query:
            since = int(query["date_updated_gt"][0])
            rows = [t for t in rows if int(t["date_updated"]) > since]
        chunk = rows[page * self.page_size : (page + 1) * self.page_size]
        markdown = query.get("include_markdown_description", ["false"])[0] == "true"
        result = []
        for row in chunk:
            row = copy.deepcopy(row)
            if not markdown:
                row.pop("markdown_description", None)
            result.append(row)
        return {"tasks": result, "last_page": (page + 1) * self.page_size >= len(rows)}

    def find_task(self, task_id):
        """A copy of the task ``task_id`` (from any List), or None."""
        row = next((t for tasks in self.tasks.values() for t in tasks if t["id"] == task_id), None)
        return copy.deepcopy(row) if row is not None else None

    def handle(self, method, url, headers):
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        self.requests.append((method, url, dict(headers)))
        if parsed.hostname != "api.clickup.com":
            if url in self.files:
                status, content = self.files[url]
                return response(status, content=content)
            return response(404)
        path = parsed.path.removeprefix("/api/v2")
        if path in self.fail:
            return response(self.fail[path], {"err": "nope"})
        if headers.get("Authorization") != self.token:
            return response(401, {"err": "Token invalid", "ECODE": "OAUTH_025"})
        parts = path.strip("/").split("/")
        if parts == ["user"]:
            return response(body={"user": self.user})
        if parts == ["team"]:
            return response(body={"teams": self.teams})
        if len(parts) == 3 and parts[0] == "team" and parts[2] == "space":
            return response(body={"spaces": self.spaces.get(parts[1], [])})
        if len(parts) == 3 and parts[0] == "space" and parts[2] == "folder":
            return response(body={"folders": self.folders.get(parts[1], [])})
        if len(parts) == 3 and parts[0] == "space" and parts[2] == "list":
            return response(body={"lists": self.folderless.get(parts[1], [])})
        if len(parts) == 2 and parts[0] == "folder":
            for folders in self.folders.values():
                for folder in folders:
                    if folder["id"] == parts[1]:
                        return response(body=folder)
            return response(404)
        if len(parts) == 2 and parts[0] == "list":
            detail = self.list_details.get(parts[1])
            return response(body=detail) if detail else response(404)
        if len(parts) == 3 and parts[0] == "list" and parts[2] == "task":
            return response(body=self.task_page(parts[1], query))
        if len(parts) == 2 and parts[0] == "task":
            row = self.find_task(parts[1])
            if row is None:
                if parts[1] in self.attachments:
                    return response(body={"id": parts[1], "attachments": self.attachments[parts[1]]})
                return response(404, {"err": "Task not found, deleted", "ECODE": "ITEM_013"})
            if query.get("include_markdown_description", ["false"])[0] != "true":
                row.pop("markdown_description", None)
            return response(body={**row, "attachments": self.attachments.get(parts[1], [])})
        if len(parts) == 3 and parts[0] == "task" and parts[2] == "comment":
            rows = sorted(self.comments.get(parts[1], []), key=lambda c: int(c["date"]), reverse=True)
            if "start" in query:
                start = int(query["start"][0])
                rows = [c for c in rows if int(c["date"]) < start]
            return response(body={"comments": rows[:25]})
        if len(parts) == 3 and parts[0] == "comment" and parts[2] == "reply":
            return response(body={"comments": self.replies.get(parts[1], [])})
        return response(404)

    def paths(self):
        return [urlparse(url).path.removeprefix("/api/v2") for _, url, _ in self.requests]

    @contextmanager
    def serve(self):
        def send(client, method, url, headers, **kwargs):
            return self.handle(method, url, headers)

        with (
            patch.object(PluginHTTPClient, "_send", autospec=True, side_effect=send),
            patch("plane.plugins.clickup.client.PAGE_SIZE", self.page_size),
        ):
            yield self
