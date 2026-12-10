# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ClickUp plugin without the database: manifest, mappings, safe HTML, client (rate limits, attachments),
settings hooks, options and the importer's paging/cursor. ClickUp is faked (``clickup_fake``)."""

from datetime import date
from html.parser import HTMLParser
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from plane.plugins.base import PluginAuthError, PluginContext, PluginError, PluginValidationError
from plane.plugins.clickup.client import ClickUpClient
from plane.plugins.clickup.content import comment_to_html, markdown_to_html, text_to_html
from plane.plugins.clickup.importer import ClickUpImporter, map_priority, status_category
from plane.plugins.http import PluginHTTPClient
from plane.plugins.registry import check_plugin, get_plugin

from .clickup_fake import HOUR, T0, TOKEN, FakeClickUp, offline, response, task

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _offline():
    with offline():
        yield


def plugin():
    return get_plugin("clickup")


def context(workspace_settings=None, project_settings=None, timezone="UTC"):
    return PluginContext(
        plugin=plugin(),
        workspace=None,
        workspace_settings={"api_token": TOKEN, **(workspace_settings or {})},
        project=SimpleNamespace(timezone=timezone),
        project_settings={"space_id": "S1", "list_id": "L1", **(project_settings or {})},
    )


NOW = T0 + 100 * 24 * HOUR


def importer(api, clock_ms=NOW, timezone="UTC", **project_settings):
    client = ClickUpClient(TOKEN, sleep=lambda s: None)
    return ClickUpImporter(
        context(project_settings=project_settings, timezone=timezone), client=client, clock=lambda: clock_ms / 1000
    )


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def tags_of(html):
    parser = _Tags()
    parser.feed(html)
    return parser.tags


# ------------------------------------------------------------------------------------------------------------------
# Manifest and mappings
# ------------------------------------------------------------------------------------------------------------------


def test_manifest():
    p = plugin()
    assert p is not None and p.is_importer and not p.hidden
    check_plugin(p, "clickup")
    manifest = p.manifest()
    assert manifest["icon"] == "clickup"
    workspace = {f["key"]: f for f in manifest["workspace_settings_schema"]}
    assert workspace["api_token"]["kind"] == "secret" and workspace["api_token"]["required"]
    # optional: the teams can only be listed once the token is saved
    assert workspace["team_id"]["options_source"] == "teams" and not workspace["team_id"]["required"]
    project = {f["key"]: f for f in manifest["project_settings_schema"]}
    assert project["list_id"]["depends_on"] == ["space_id"]
    assert project["sprint_folder_id"]["depends_on"] == ["space_id"]
    assert project["include_closed"]["default"] is True
    assert {"status_map", "epic_mode", "archive_deleted", "sync_interval_minutes"} <= set(project)


@pytest.mark.parametrize(
    "name,kind,expected",
    [
        ("to do", "open", "unstarted"),
        ("Backlog", "open", "backlog"),
        ("backlog", "custom", "backlog"),
        ("in progress", "custom", "started"),
        ("review", "custom", "started"),
        ("complete", "done", "completed"),
        ("closed", "closed", "completed"),
        ("Won't do", "done", "cancelled"),
        ("cancelled", "closed", "cancelled"),
        ("whatever", "", ""),
    ],
)
def test_status_category(name, kind, expected):
    assert status_category(name, kind) == expected


def test_priority():
    assert map_priority({"priority": "urgent"}) == "urgent"
    assert map_priority({"priority": "high"}) == "high"
    assert map_priority({"priority": "normal"}) == "medium"
    assert map_priority({"priority": "low"}) == "low"
    assert map_priority(None) == "none"
    assert map_priority({"priority": "weird"}) == "none"


# ------------------------------------------------------------------------------------------------------------------
# Safe HTML
# ------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "markdown",
    [
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "[click](javascript:alert(1))",
        "[click](JaVaScRiPt:alert(1))",
        "![x](javascript:alert(1))",
        '[x](https://a.com/"onmouseover="alert(1))',
        "<a href='javascript:alert(1)'>x</a>",
        "**<iframe src=//evil>**",
        "`<svg onload=alert(1)>`",
        "| <b onclick=x> | b |\n|---|---|\n| 1 | 2 |",
        "> <style>body{}</style>",
        "[x](data:text/html;base64,PHNjcmlwdD4=)",
        "&#106;avascript:alert(1)",
    ],
)
def test_markdown_never_lets_html_through(markdown):
    html = markdown_to_html(markdown)
    for tag, attrs in tags_of(html):
        assert tag in {
            "p",
            "br",
            "strong",
            "em",
            "s",
            "code",
            "a",
            "table",
            "thead",
            "tbody",
            "tr",
            "th",
            "td",
            "blockquote",
        }, html
        assert set(attrs) <= {"href", "rel"}, html
        if "href" in attrs:
            assert attrs["href"].startswith("https://"), html


def test_markdown_subset():
    html = markdown_to_html(
        "# Title\nSome **bold**, *it*, ~~gone~~, `x<y` and [a link](https://example.com/a?b=1&c=2).\nnext line\n\n"
        "- one\n  - nested\n- [x] done\n1. first\n\n> quoted\n\n```\nif a < b:\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"
    )
    assert "<h1>Title</h1>" in html
    assert "<strong>bold</strong>" in html and "<em>it</em>" in html and "<s>gone</s>" in html
    assert "<code>x&lt;y</code>" in html
    assert '<a href="https://example.com/a?b=1&amp;c=2" rel="noopener noreferrer nofollow">a link</a>' in html
    assert "<br>next line" in html
    assert "<ul><li>one<ul><li>nested</li></ul></li><li>\u2611 done</li></ul><ol><li>first</li></ol>" in html
    assert "<blockquote><p>quoted</p></blockquote>" in html
    assert "<pre><code>if a &lt; b:</code></pre>" in html
    assert (
        "<table><thead><tr><th>a</th><th>b</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>"
        in html
    )
    assert markdown_to_html("snake_case_name and 2*3*4") == "<p>snake_case_name and 2*3*4</p>"
    assert markdown_to_html("") == "" and markdown_to_html("  \n ") == ""


def test_plain_text_and_comments():
    assert text_to_html("a <b>\nb\n\nc") == "<p>a &lt;b&gt;<br>b</p><p>c</p>"
    html = comment_to_html(
        {
            "comment": [
                {"text": "Hello "},
                {"text": "world", "attributes": {"bold": True}},
                {"text": "\n"},
                {"text": "one"},
                {"text": "\n", "attributes": {"list": {"list": "bullet"}}},
                {"text": "<script>alert(1)</script>"},
                {"text": "\n", "attributes": {"list": "bullet"}},
                {"type": "tag", "user": {"username": "jane"}},
                {"text": " see "},
                {"text": "this", "attributes": {"link": "javascript:alert(1)"}},
                {"text": " and "},
                {"text": "that", "attributes": {"link": "https://example.com"}},
                {"text": "\n"},
            ],
            "comment_text": "ignored",
        }
    )
    assert html.startswith("<p>Hello <strong>world</strong></p><ul><li>one</li><li>&lt;script&gt;")
    assert "@jane see this and " in html and "javascript" not in html
    assert '<a href="https://example.com" rel="noopener noreferrer nofollow">that</a>' in html
    assert comment_to_html({"comment": [], "comment_text": "plain <i>x</i>"}) == "<p>plain &lt;i&gt;x&lt;/i&gt;</p>"


# ------------------------------------------------------------------------------------------------------------------
# Client
# ------------------------------------------------------------------------------------------------------------------


def _client(responses, now=1000.0):
    sleeps = []
    client = ClickUpClient(TOKEN, sleep=sleeps.append, clock=lambda: now)
    send = patch.object(PluginHTTPClient, "_send", side_effect=responses)
    return client, sleeps, send


def test_429_waits_for_the_rate_limit_reset():
    client, sleeps, send = _client([response(429, headers={"X-RateLimit-Reset": "1012"}), response(body={"user": {}})])
    with send as mocked:
        client.me()
    assert sleeps == [12.0]
    assert mocked.call_args_list[0].args[2]["Authorization"] == TOKEN
    # Retry-After wins when present
    client, sleeps, send = _client(
        [response(429, headers={"Retry-After": "3", "X-RateLimit-Reset": "1050"}), response(body={"user": {}})]
    )
    with send:
        client.me()
    assert sleeps == [3.0]


def test_waits_before_the_next_request_when_no_requests_are_left():
    client, sleeps, send = _client(
        [
            response(body={"teams": []}, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1030"}),
            response(body={"user": {"username": "jane"}}, headers={"X-RateLimit-Remaining": "99"}),
        ]
    )
    with send:
        client.teams()
        assert sleeps == []
        client.me()
    assert sleeps == [30.0]


def test_auth_errors():
    client, _, send = _client([response(401, {"err": "Token invalid"})])
    with send, pytest.raises(PluginAuthError):
        client.me()


def test_attachment_downloads_send_no_token_unless_clickup_asks():
    api = FakeClickUp()
    url = "https://t900.p.clickup-attachments.com/t900/abc/file.txt"
    api.files[url] = (200, b"hello")
    with api.serve():
        assert ClickUpClient(TOKEN).download_attachment(url, 100) == b"hello"
    assert "Authorization" not in api.requests[-1][2]

    api = FakeClickUp()
    calls = []

    def files(client, method, url, headers, **kwargs):
        calls.append(headers.get("Authorization"))
        return response(200, content=b"secret") if headers.get("Authorization") == TOKEN else response(401)

    with patch.object(PluginHTTPClient, "_send", autospec=True, side_effect=files):
        assert ClickUpClient(TOKEN).download_attachment(url, 100) == b"secret"
        assert calls == [None, TOKEN]
        # another host: the token is never sent, and a refusal is not an auth error of the link
        calls.clear()
        with pytest.raises(PluginError) as error:
            ClickUpClient(TOKEN).download_attachment("https://s3.amazonaws.com/bucket/f.txt", 100)
        assert not isinstance(error.value, PluginAuthError)
        assert calls == [None]


# ------------------------------------------------------------------------------------------------------------------
# Settings hooks and options
# ------------------------------------------------------------------------------------------------------------------


def test_connection_test():
    api = FakeClickUp()
    with api.serve():
        assert plugin().validate_workspace_settings(context()) == "Connected as jane."
        with pytest.raises(PluginValidationError) as error:
            plugin().validate_workspace_settings(context({"team_id": "nope"}))
        assert error.value.field == "team_id"
        api.teams.append({"id": "901", "name": "Other"})
        assert "pick the ClickUp Workspace" in plugin().validate_workspace_settings(context())
        assert plugin().validate_workspace_settings(context({"team_id": "901"})) == "Connected as jane."
        with pytest.raises(PluginAuthError):
            plugin().validate_workspace_settings(context({"api_token": "pk_wrong"}))
    with pytest.raises(PluginValidationError):
        plugin().validate_workspace_settings(context({"api_token": ""}))


def test_options():
    api = FakeClickUp()
    p = plugin()
    with api.serve():
        assert [o.as_dict() for o in p.list_options("teams", context())] == [
            {"value": "900", "label": "Acme", "description": ""}
        ]
        # the only team is used when none is picked
        assert [o.value for o in p.list_options("spaces", context())] == ["S1", "S2"]
        assert [o.value for o in p.list_options("spaces", context(), query="mark")] == ["S2"]
        lists = p.list_options("lists", context(), params={"space_id": "S1"})
        assert [(o.value, o.label, o.description) for o in lists] == [
            ("L1", "Product", "3 tasks"),
            ("SP1", "Sprint Folder / Sprint 1 (1/1 - 1/14)", ""),
            ("SP2", "Sprint Folder / Sprint 2 (1/15 - 1/28)", ""),
            ("L2", "Roadmap / Q1", ""),
        ]
        assert p.list_options("lists", context(), params={"space_id": ""}) == []
        # Folders named like a Sprint Folder come first
        api.folders["S1"].reverse()
        folders = p.list_options("sprint_folders", context(), params={"space_id": "S1"})
        assert [(o.value, o.description) for o in folders] == [("none", ""), ("F1", ""), ("F2", "")]
        assert [
            o.value for o in p.list_options("sprint_folders", context(), query="road", params={"space_id": "S1"})
        ] == ["none", "F2"]
        api.teams.append({"id": "901", "name": "Other"})
        with pytest.raises(PluginValidationError) as error:
            p.list_options("spaces", context())
        assert error.value.field == "team_id"
        assert [o.value for o in p.list_options("spaces", context({"team_id": "900"}))] == ["S1", "S2"]
        with pytest.raises(PluginValidationError):
            p.list_options("nope", context())
    with pytest.raises(PluginValidationError):
        p.list_options("teams", context({"api_token": ""}))


def test_project_settings_validation():
    api = FakeClickUp()
    p = plugin()
    with api.serve():
        p.validate_project_settings(context(project_settings={"sprint_folder_id": "F1"}))
        p.validate_project_settings(context(project_settings={"sprint_folder_id": "none"}))
        with pytest.raises(PluginValidationError) as error:
            p.validate_project_settings(context(project_settings={"space_id": "S2"}))
        assert error.value.field == "list_id"
        with pytest.raises(PluginValidationError) as error:
            p.validate_project_settings(context(project_settings={"list_id": ""}))
        assert error.value.field == "list_id"
        api.folders["S2"] = [{"id": "F9", "name": "Sprints", "space": {"id": "S2"}, "lists": []}]
        with pytest.raises(PluginValidationError) as error:
            p.validate_project_settings(context(project_settings={"sprint_folder_id": "F9"}))
        assert error.value.field == "sprint_folder_id"


# ------------------------------------------------------------------------------------------------------------------
# Importer
# ------------------------------------------------------------------------------------------------------------------


def test_task_mapping():
    api = FakeClickUp()
    api.tasks["L1"] = [
        task(
            "t1",
            "Login page",
            T0,
            custom_id="ENG-1",
            status="in progress",
            status_type="custom",
            priority={"priority": "normal"},
            assignees=[{"id": 7, "username": "alice", "email": "alice@example.com"}, {"id": 8, "username": "noemail"}],
            tags=[{"name": "bug"}, {"name": "backend"}],
            markdown_description="Build **it** <script>x</script>",
            text_content="Build it",
            # 2026-01-02T02:00Z is still Jan 1st in Sao Paulo
            start_date=str(T0 + 26 * HOUR),
            due_date=str(T0 + 10 * 24 * HOUR),
            parent="t0",
            locations=[{"id": "SP2", "name": "Sprint 2"}],
        )
    ]
    with api.serve():
        imp = importer(api, timezone="America/Sao_Paulo", sprint_folder_id="F1")
        batch = imp.fetch_changes({})
    item = batch.items[0]
    assert (item.external_id, item.key, item.url, item.title) == (
        "t1",
        "ENG-1",
        "https://app.clickup.com/t/t1",
        "Login page",
    )
    assert item.description_html == "<p>Build <strong>it</strong> &lt;script&gt;x&lt;/script&gt;</p>"
    assert (item.status_id, item.status_name, item.status_category) == ("in progress", "in progress", "started")
    assert item.priority == "medium"
    assert item.assignee_emails == ["alice@example.com"]
    assert (item.reporter_email, item.reporter_name) == ("carol@nowhere.com", "Carol")
    assert item.labels == ["bug", "backend"]
    assert item.parent_external_id == "t0" and item.epic_external_id is None and not item.is_epic
    assert item.start_date == date(2026, 1, 1) and item.due_date == date(2026, 1, 10)
    assert item.sprint.external_id == "SP2" and item.sprint.name.startswith("Sprint 2")
    assert item.sprint.state == "closed" and item.estimate is None
    # no markdown: plain text
    assert ClickUpImporter.description_html({"text_content": "a\nb"}) == "<p>a<br>b</p>"


def test_paging_and_incremental_cursor():
    api = FakeClickUp(page_size=2)
    api.tasks["L1"] = [
        task("t1", "One", T0, T0 + 5 * HOUR),
        task("t2", "Two", T0 + HOUR, T0 + 2 * HOUR),
        task("t3", "Three", T0 + 2 * HOUR, T0 + 3 * HOUR, status="complete", status_type="closed"),
        task("t4", "Sub", T0 + 3 * HOUR, T0 + 4 * HOUR, parent="t1"),
    ]
    now = T0 + 10 * HOUR
    with api.serve():
        imp = importer(api, clock_ms=now)
        first = imp.fetch_changes({})
        assert first.has_more and [i.external_id for i in first.items] == ["t1", "t2"]
        assert first.cursor == {"since": None, "page": 1, "pass_start": now, "max_seen": T0 + 5 * HOUR}
        second = imp.fetch_changes(first.cursor)
        assert not second.has_more and [i.external_id for i in second.items] == ["t3", "t4"]
        assert second.items[1].parent_external_id == "t1"
        assert second.items[0].status_category == "completed"
        assert second.cursor == {"since": T0 + 5 * HOUR}

        # nothing changed: an empty page, the cursor stays
        third = imp.fetch_changes(second.cursor)
        assert third.items == [] and third.cursor == {"since": T0 + 5 * HOUR}
        assert "date_updated_gt=" + str(T0 + 5 * HOUR) in api.requests[-1][1]

        # a change: only that task; the next "since" never passes the pass start minus the safety margin
        api.tasks["L1"][1]["date_updated"] = str(now - 60 * 1000)
        fourth = imp.fetch_changes(third.cursor)
        assert [i.external_id for i in fourth.items] == ["t2"]
        assert fourth.cursor == {"since": now - 5 * 60 * 1000}
    first_url = api.requests[0][1]
    for param in (
        "page=0",
        "subtasks=true",
        "include_closed=true",
        "include_timl=true",
        "include_markdown_description=true",
    ):
        assert param in first_url
    assert "date_updated_gt" not in first_url


def test_closed_tasks_are_left_out_of_the_first_import_only():
    api = FakeClickUp()
    api.tasks["L1"] = [task("t1", "Open", T0), task("t2", "Closed", T0 + HOUR, status="complete", status_type="closed")]
    with api.serve():
        imp = importer(api, include_closed=False)
        first = imp.fetch_changes({})
        assert [i.external_id for i in first.items] == ["t1"]
        assert "include_closed=false" in api.requests[-1][1]
        assert first.cursor == {"since": NOW - 5 * 60 * 1000}
        # t2 was closed before the first import: still left out; t1 closed afterwards: updated
        api.tasks["L1"][0].update(status={"status": "complete", "type": "closed"}, date_updated=str(NOW + HOUR))
        second = imp.fetch_changes(first.cursor)
        assert [i.external_id for i in second.items] == ["t1"]
        assert second.items[0].status_category == "completed"
        assert "include_closed=true" in api.requests[-1][1]


def test_comments_attachments_and_statuses():
    api = FakeClickUp()
    api.tasks["L1"] = [task("t1", "One", T0)]
    # 30 comments: two pages (25 newest, then the older ones), one with replies
    api.comments["t1"] = [
        {
            "id": f"c{i}",
            "comment": [{"text": f"comment {i}\n"}],
            "comment_text": f"comment {i}",
            "user": {"id": 7, "username": "alice", "email": "alice@example.com"},
            "date": str(T0 + i * 1000),
            "reply_count": 1 if i == 3 else 0,
        }
        for i in range(30)
    ]
    api.replies["c3"] = [
        {"id": "r1", "comment_text": "a reply", "user": {"username": "zed", "email": ""}, "date": str(T0 + 3500)}
    ]
    api.attachments["t1"] = [
        {
            "id": "a1",
            "title": "notes.txt",
            "extension": "txt",
            "mimetype": "text/plain",
            "size": 5,
            "url": "https://t900.p.clickup-attachments.com/a1/notes.txt",
        },
        {"id": "a2", "title": "deleted.png", "url": "https://x/y", "deleted": True},
        {"id": "a3", "title": "photo", "extension": "png", "url": "https://t900.p.clickup-attachments.com/a3/photo"},
    ]
    api.files["https://t900.p.clickup-attachments.com/a1/notes.txt"] = (200, b"hello")
    with api.serve():
        imp = importer(api)
        item = imp.fetch_changes({}).items[0]
        assert not any("/comment" in p for p in api.paths())  # lazy
        comments = list(item.comments)
        assert [c.external_id for c in comments][:5] == ["c0", "c1", "c2", "c3", "r1"]
        assert len(comments) == 31 and comments[0].body_html == "<p>comment 0</p>"
        assert comments[0].author_email == "alice@example.com" and comments[4].author_name == "zed"
        attachments = list(item.attachments)
        assert [(a.external_id, a.filename, a.mime_type) for a in attachments] == [
            ("a1", "notes.txt", "text/plain"),
            ("a3", "photo.png", "image/png"),
        ]
        assert attachments[0].download() == b"hello"
        statuses = imp.list_statuses()
        users = imp.list_users()
    assert [(s.external_id, s.name, s.category) for s in statuses] == [
        ("to do", "to do", "unstarted"),
        ("in progress", "in progress", "started"),
        ("won't do", "won't do", "cancelled"),
        ("complete", "complete", "completed"),
    ]
    assert [(u.external_id, u.email, u.name) for u in users] == [("7", "alice@example.com", "alice")]


def test_sprints_from_the_sprint_lists_when_locations_are_missing():
    api = FakeClickUp()
    api.tasks["L1"] = [task("t1", "One", T0), task("t2", "Two", T0 + 1), task("t3", "Three", T0 + 2)]
    api.tasks["SP1"] = [task("t1", "One", T0)]
    api.tasks["SP2"] = [task("t1", "One", T0), task("t2", "Two", T0 + 1)]
    with api.serve():
        items = importer(api, sprint_folder_id="F1").fetch_changes({}).items
        # the most recent sprint wins
        assert [i.sprint.external_id if i.sprint else None for i in items] == ["SP2", "SP2", None]
        assert items[0].sprint.start_date.timestamp() * 1000 == T0 + 14 * 24 * HOUR
        # without a Sprint Folder no sprint request is made
        api.requests.clear()
        assert all(i.sprint is None for i in importer(api).fetch_changes({}).items)
        assert all(i.sprint is None for i in importer(api, sprint_folder_id="none").fetch_changes({}).items)
        assert api.paths() == ["/list/L1/task", "/list/L1/task"]


def test_external_ids_for_deletions():
    api = FakeClickUp(page_size=2)
    api.tasks["L1"] = [
        task(f"t{i}", "x", T0 + i, status="complete" if i == 2 else "to do", status_type="closed" if i == 2 else "open")
        for i in range(5)
    ]
    with api.serve():
        assert importer(api).list_external_ids() == {"t0", "t1", "t2", "t3", "t4"}
        with patch("plane.plugins.clickup.importer.MAX_ID_PAGES", 2):
            assert importer(api).list_external_ids() is None


def test_missing_list_is_a_validation_error():
    with pytest.raises(PluginValidationError):
        importer(MagicMock(), list_id="").fetch_changes({})
    with pytest.raises(PluginValidationError):
        importer(MagicMock(), list_id="").fetch_items(["t1"])


def test_fetch_items_reads_each_task():
    api = FakeClickUp()
    api.tasks["L1"] = [
        task("t1", "One", T0, markdown_description="**bold**", locations=[{"id": "SP2", "name": "Sprint 2"}]),
        task("t2", "Two", T0 + 1, parent="t1", archived=True),
        task("t5", "Elsewhere", T0 + 2, list={"id": "L2"}, locations=[{"id": "L1"}]),  # added to L1 too
    ]
    api.tasks["L2"] = [task("t9", "Other list", T0, list={"id": "L2"})]
    api.comments["t1"] = [{"id": "c1", "comment_text": "hi", "user": {"username": "a"}, "date": str(T0)}]
    api.attachments["t1"] = [{"id": "a1", "title": "n.txt", "url": "https://t900.p.clickup-attachments.com/a1/n.txt"}]
    with api.serve():
        imp = importer(api, sprint_folder_id="F1")
        items = imp.fetch_items(["t1", "t2", "t5", "t9", "gone"])
        task_reads = [(m, url) for m, url, _ in api.requests if "/task/" in url]
        # comments are still read lazily, attachments come with the task
        assert not any("/comment" in url for _, url in task_reads)
        assert [c.external_id for c in items[0].comments] == ["c1"]
        assert [a.external_id for a in items[0].attachments] == ["a1"]
    # missing and other-List tasks are left out; archived ones come back as deleted
    assert [i.external_id for i in items] == ["t1", "t2", "t5"]
    assert items[1].is_deleted and items[1].parent_external_id == "t1"
    assert items[0].description_html == "<p><strong>bold</strong></p>"
    assert items[0].sprint.external_id == "SP2"
    assert [url.split("?")[0].removeprefix("https://api.clickup.com/api/v2") for _, url in task_reads] == [
        "/task/t1",
        "/task/t2",
        "/task/t5",
        "/task/t9",
        "/task/gone",
    ]
    assert all("include_markdown_description=true" in url and "include_subtasks=false" in url for _, url in task_reads)


def test_fetch_items_waits_for_the_rate_limit():
    api = FakeClickUp()
    api.tasks["L1"] = [task("t1", "One", T0)]
    sleeps = []
    answers = iter([response(429, headers={"X-RateLimit-Reset": str(NOW / 1000 + 20)})])

    def send(client, method, url, headers, **kwargs):
        limited = next(answers, None)
        return limited if limited is not None else api.handle(method, url, headers)

    with patch.object(PluginHTTPClient, "_send", autospec=True, side_effect=send):
        client = ClickUpClient(TOKEN, sleep=sleeps.append, clock=lambda: NOW / 1000)
        imp = ClickUpImporter(context(), client=client, clock=lambda: NOW / 1000)
        assert [i.external_id for i in imp.fetch_items(["t1"])] == ["t1"]
    assert sleeps == [20.0]


def test_fetch_items_raises_other_errors():
    api = FakeClickUp()
    api.tasks["L1"] = [task("t1", "One", T0)]
    api.fail["/task/t1"] = 500
    with api.serve():
        imp = ClickUpImporter(context(), client=ClickUpClient(TOKEN, sleep=lambda s: None, max_retries=0))
        with pytest.raises(PluginError) as error:
            imp.fetch_items(["t1"])
    assert error.value.code == "http_500"
    api.token = "pk_rotated"
    api.fail.clear()
    with api.serve(), pytest.raises(PluginAuthError):
        importer(api).fetch_items(["t1"])
