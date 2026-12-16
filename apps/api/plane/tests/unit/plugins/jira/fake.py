# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""An in-memory Jira Cloud site for the Jira plugin tests: answers the requests the plugin makes (patched in at
``JiraHTTPClient._send``, so the real client logic — auth header, retries, errors — still runs)."""

# Python imports
import base64
import json
import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

# Module imports
from plane.plugins.jira.client import JiraHTTPClient

SITE = "https://acme.atlassian.net"
EMAIL = "bot@acme.com"
TOKEN = "secret-token"

FIELDS = [
    {"id": "summary", "name": "Summary", "custom": False, "schema": {"type": "string", "system": "summary"}},
    {
        "id": "customfield_10020",
        "name": "Sprint",
        "custom": True,
        "schema": {"type": "array", "custom": "com.pyxis.greenhopper.jira:gh-sprint"},
    },
    {
        "id": "customfield_10014",
        "name": "Epic Link",
        "custom": True,
        "schema": {"type": "any", "custom": "com.pyxis.greenhopper.jira:gh-epic-link"},
    },
    {
        "id": "customfield_10016",
        "name": "Story point estimate",
        "custom": True,
        "schema": {"type": "number", "custom": "com.pyxis.greenhopper.jira:jsw-story-points"},
    },
    {
        "id": "customfield_10015",
        "name": "Start date",
        "custom": True,
        "schema": {"type": "date", "custom": "com.atlassian.jira.plugin.system.customfieldtypes:datepicker"},
    },
]

STATUSES = [
    {"id": "1", "name": "To Do", "statusCategory": {"key": "new"}},
    {"id": "3", "name": "In Progress", "statusCategory": {"key": "indeterminate"}},
    {"id": "5", "name": "Done", "statusCategory": {"key": "done"}},
    {"id": "6", "name": "Won't Do", "statusCategory": {"key": "done"}},
    {"id": "9", "name": "Elsewhere", "statusCategory": {"key": "new"}},
]

ISSUE_TYPES = {
    "Epic": {"id": "10000", "name": "Epic", "hierarchyLevel": 1, "subtask": False},
    "Story": {"id": "10001", "name": "Story", "hierarchyLevel": 0, "subtask": False},
    "Bug": {"id": "10002", "name": "Bug", "hierarchyLevel": 0, "subtask": False},
    "Subtask": {"id": "10003", "name": "Subtask", "hierarchyLevel": -1, "subtask": True},
}


def jira_time(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000+0000")


def doc(*paragraphs):
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": p}]} for p in paragraphs],
    }


def _response(status_code=200, body=None, headers=None, content=b""):
    response = MagicMock()
    response.status_code = status_code
    response.headers = headers or {}
    response.json.return_value = body
    response.content = json.dumps(body).encode() if body is not None else content
    response.iter_content.return_value = [content] if content else []
    return response


class FakeJira:
    def __init__(self):
        self.now = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
        self.tz = "America/Sao_Paulo"
        self.issues = {}  # id -> issue (fields as v3 returns them)
        self.on_board = set()  # ids listed by the board
        self.comments = {}  # id -> full comment list (when the issue only carries part of them)
        self.files = {}  # attachment id -> bytes
        self.boards = [
            {"id": 1, "name": "Web", "type": "scrum", "location": {"projectKey": "WEB", "displayName": "Website"}},
            {"id": 2, "name": "Ops", "type": "kanban", "location": {"projectKey": "OPS", "displayName": "Ops"}},
        ]
        self.columns = [
            {"name": "To Do", "statuses": [{"id": "1"}]},
            {"name": "Doing", "statuses": [{"id": "3"}]},
            {"name": "Done", "statuses": [{"id": "5"}, {"id": "6"}, {"id": "77"}]},
        ]
        self.valid_auth = "Basic " + base64.b64encode(f"{EMAIL}:{TOKEN}".encode()).decode()
        self.reject_auth = False
        self.calls = []
        self.board_jql = []
        self.bad_jql = "bad jql"
        self.rendered = {}  # issue id -> renderedFields (returned when bulkfetch expands renderedFields)
        self.rendered_comments = {}  # comment id -> renderedBody (comment API with expand=renderedBody)
        self.dev = {}  # issue id -> {"summary": {...}, "detail": {(applicationType, dataType): body}}
        self.dev_status = None  # an HTTP status every dev-status request answers with (e.g. 404)
        self.bulk_bodies = []

    # -- data builders -------------------------------------------------------------------------------------------

    def tick(self, minutes=1):
        self.now += timedelta(minutes=minutes)
        return self.now

    def add(self, issue_id, key, summary, issuetype="Story", on_board=True, updated=None, **fields):
        updated = updated or self.tick()
        data = {
            "summary": summary,
            "issuetype": ISSUE_TYPES[issuetype],
            "status": STATUSES[0],
            "priority": {"name": "Medium"},
            "labels": [],
            "created": jira_time(updated - timedelta(days=1)),
            "updated": jira_time(updated),
            "description": None,
            "comment": {"comments": [], "total": 0, "maxResults": 5000, "startAt": 0},
            "attachment": [],
        }
        data.update(fields)
        self.issues[str(issue_id)] = {"id": str(issue_id), "key": key, "fields": data}
        if on_board:
            self.on_board.add(str(issue_id))
        return self.issues[str(issue_id)]

    def touch(self, issue_id, minutes=1, **fields):
        issue = self.issues[str(issue_id)]
        issue["fields"].update(fields)
        issue["fields"]["updated"] = jira_time(self.tick(minutes))
        return issue

    def parent_ref(self, issue_id):
        issue = self.issues[str(issue_id)]
        return {"id": issue["id"], "key": issue["key"], "fields": {"issuetype": issue["fields"]["issuetype"]}}

    # -- HTTP ----------------------------------------------------------------------------------------------------

    @contextmanager
    def patched(self):
        fake = self

        def send(client, method, url, headers, **kwargs):
            return fake.handle(method, url, headers, **kwargs)

        with patch.object(JiraHTTPClient, "_send", send):
            yield self

    def count(self, fragment):
        return sum(1 for _, url in self.calls if fragment in url)

    def handle(self, method, url, headers, **kwargs):
        self.calls.append((method, url))
        parsed = urlparse(url)
        assert f"{parsed.scheme}://{parsed.netloc}" == SITE, url
        if self.reject_auth or headers.get("Authorization") != self.valid_auth:
            return _response(401, {"errorMessages": ["Unauthorized"]})
        query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
        path = parsed.path
        body = json.loads(kwargs["data"]) if kwargs.get("data") else None

        if path == "/rest/api/3/myself":
            return _response(200, {"displayName": "Jira Bot", "emailAddress": EMAIL, "timeZone": self.tz})
        if path == "/rest/api/3/field":
            return _response(200, FIELDS)
        if path == "/rest/api/3/status":
            return _response(200, STATUSES)
        if path == "/rest/agile/1.0/board":
            name = (query.get("name") or "").lower()
            values = [b for b in self.boards if name in b["name"].lower()]
            start = int(query.get("startAt") or 0)
            size = int(query.get("maxResults") or 50)
            return _response(
                200,
                {
                    "values": values[start : start + size],
                    "startAt": start,
                    "isLast": start + size >= len(values),
                },
            )
        match = re.fullmatch(r"/rest/agile/1.0/board/(\d+)(/configuration)?", path)
        if match:
            board = next((b for b in self.boards if str(b["id"]) == match.group(1)), None)
            if board is None:
                return _response(404, {"errorMessages": ["Board does not exist"]})
            if match.group(2):
                return _response(
                    200,
                    {
                        "id": board["id"],
                        "columnConfig": {"columns": self.columns},
                        "estimation": {"type": "field", "field": {"fieldId": "customfield_10016"}},
                    },
                )
            return _response(200, board)
        match = re.fullmatch(r"/rest/software/1.0/board/(\d+)/issue", path)
        if match:
            return self.board_issues(query)
        if path == "/rest/api/3/issue/bulkfetch":
            assert method == "POST"
            return self.bulkfetch(body)
        match = re.fullmatch(r"/rest/api/3/issue/(\w+)/comment", path)
        if match:
            rows = self.comments.get(match.group(1), [])
            start = int(query.get("startAt") or 0)
            size = int(query.get("maxResults") or 100)
            page = rows[start : start + size]
            if query.get("expand") == "renderedBody":
                page = [
                    {**row, "renderedBody": self.rendered_comments[row["id"]]}
                    if row["id"] in self.rendered_comments
                    else row
                    for row in page
                ]
            return _response(200, {"comments": page, "startAt": start, "total": len(rows)})
        if path.startswith("/rest/dev-status/latest/issue/"):
            return self.dev_status_response(path, query)
        match = re.fullmatch(r"/rest/api/3/attachment/content/(\w+)", path)
        if match:
            assert query.get("redirect") == "false"
            if match.group(1) not in self.files:
                return _response(404, {"errorMessages": ["Not found"]})
            return _response(200, content=self.files[match.group(1)])
        return _response(404, {"errorMessages": [f"Unknown path {path}"]})

    def board_issues(self, query):
        jql = query.get("jql") or ""
        self.board_jql.append(jql)
        if self.bad_jql in jql:
            return _response(400, {"errorMessages": ["The JQL is not valid."]})
        rows = [self.issues[i] for i in self.on_board]
        match = re.search(r'updated >= "([^"]+)"', jql)
        if match:
            local = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(self.tz))
            rows = [r for r in rows if r["fields"]["updated"] >= jira_time(local)]
        if "ORDER BY updated" in jql:
            rows.sort(key=lambda r: (r["fields"]["updated"], r["key"]))
        else:
            rows.sort(key=lambda r: r["key"])
        start = int(query.get("nextPageToken") or 0)
        size = int(query.get("maxResults") or 50)
        page = rows[start : start + size]
        wanted = (query.get("fields") or "").split(",")
        body = {
            "issues": [
                {"id": r["id"], "key": r["key"], "fields": {k: v for k, v in r["fields"].items() if k in wanted}}
                for r in page
            ],
            "isLast": start + size >= len(rows),
        }
        if start + size < len(rows):
            body["nextPageToken"] = str(start + size)
        return _response(200, body)

    def bulkfetch(self, body):
        self.bulk_bodies.append(body)
        wanted = body["issueIdsOrKeys"]
        assert len(wanted) <= 100
        fields = set(body["fields"])
        expand_rendered = "renderedFields" in (body.get("expand") or [])
        found = []
        for ref in wanted:
            issue = self.issues.get(ref) or next((i for i in self.issues.values() if i["key"] == ref), None)
            if issue is not None and issue not in found:
                found.append(issue)
        found.sort(key=lambda i: int(i["id"]))
        issues = []
        for i in found:
            row = {"id": i["id"], "key": i["key"], "fields": {k: v for k, v in i["fields"].items() if k in fields}}
            if expand_rendered:
                row["renderedFields"] = self.rendered.get(i["id"], {})
            issues.append(row)
        return _response(200, {"issues": issues, "issueErrors": []})

    def dev_status_response(self, path, query):
        if self.dev_status is not None:
            return _response(self.dev_status, {"errorMessages": ["dev-status unavailable"]})
        data = self.dev.get(query.get("issueId"), {})
        if path.endswith("/summary"):
            return _response(200, {"errors": [], "summary": data.get("summary", {})})
        if path.endswith("/detail"):
            body = data.get("detail", {}).get((query.get("applicationType"), query.get("dataType")))
            return _response(200, body or {"errors": [], "detail": []})
        return _response(404, {"errorMessages": ["Unknown dev-status path"]})
