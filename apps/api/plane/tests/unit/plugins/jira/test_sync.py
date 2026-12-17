# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The Jira importer through the framework's pipeline, against an in-memory Jira (no network)."""

from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from plane.db.models import (
    Cycle,
    CycleIssue,
    ExternalObjectMap,
    FileAsset,
    InstancePlugin,
    Issue,
    IssueAssignee,
    IssueComment,
    Label,
    Module,
    ModuleIssue,
    PluginSyncRun,
    ProjectPluginLink,
    State,
    WorkspacePlugin,
)
from plane.license.utils.encryption import encrypt_data
from plane.plugins.importer import engine
from plane.plugins.importer.engine import plugin_context, sync_link
from plane.plugins.jira import importer as jira_importer
from plane.plugins.registry import get_plugin
from plane.tests.automation_helpers import add_member, make_project, make_states, make_user, sync_pipeline

from .fake import EMAIL, SITE, TOKEN, FakeJira, _response, doc

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

SPRINT = "customfield_10020"
EPIC_LINK = "customfield_10014"
POINTS = "customfield_10016"
START = "customfield_10015"


def seed(fake):
    epic = fake.add("100", "WEB-100", "Checkout", issuetype="Epic", on_board=False, description=doc("The epic"))
    fake.add("200", "WEB-200", "Legacy epic", issuetype="Epic", on_board=False)
    fake.files["9001"] = b"hello"
    fake.add(
        "101",
        "WEB-101",
        "Pay with card",
        parent=fake.parent_ref("100"),
        status={"id": "3", "name": "In Progress", "statusCategory": {"key": "indeterminate"}},
        priority={"name": "High"},
        labels=["backend", "payments"],
        assignee={"accountId": "a", "displayName": "Alice", "emailAddress": "alice@acme.com"},
        reporter={"accountId": "c", "displayName": "Carol"},
        duedate="2026-01-09",
        **{
            START: "2026-01-03",
            POINTS: 5,
            SPRINT: [
                {"id": 1, "name": "Sprint 1", "state": "closed", "boardId": 1},
                {
                    "id": 2,
                    "name": "Sprint 2",
                    "state": "active",
                    "boardId": 1,
                    "startDate": "2026-01-01T12:00:00.000Z",
                    "endDate": "2026-01-14T12:00:00.000Z",
                },
            ],
        },
        description={
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "Use ", "marks": []},
                        {"type": "text", "text": "Stripe", "marks": [{"type": "strong"}]},
                        {"type": "text", "text": " <script>alert(1)</script>"},
                    ],
                }
            ],
        },
        comment={
            "comments": [
                {
                    "id": "5001",
                    "author": {"displayName": "Alice", "emailAddress": "alice@acme.com"},
                    "body": doc("On it"),
                    "created": "2026-01-04T10:00:00.000+0000",
                },
                {"id": "5002", "author": {"displayName": "Zed"}, "body": doc("Ping")},
            ],
            "total": 2,
        },
        attachment=[{"id": "9001", "filename": "notes.txt", "size": 5, "mimeType": "text/plain"}],
    )
    fake.add(
        "102",
        "WEB-102",
        "Write tests",
        issuetype="Subtask",
        parent=fake.parent_ref("101"),
        status={"id": "5", "name": "Done", "statusCategory": {"key": "done"}},
    )
    fake.comments["103"] = [
        {"id": f"60{n}", "author": {"displayName": "Dave"}, "body": doc(f"comment {n}")} for n in range(3)
    ]
    fake.add(
        "103",
        "WEB-103",
        "Crash on login",
        issuetype="Bug",
        status={"id": "6", "name": "Won't Do", "statusCategory": {"key": "done"}},
        priority={"name": "Blocker"},
        assignee={"accountId": "d", "displayName": "Dave"},
        comment={"comments": [fake.comments["103"][0]], "total": 3},
        **{EPIC_LINK: "WEB-200"},
    )
    return epic


@pytest.fixture
def jira():
    fake = FakeJira()
    seed(fake)
    with fake.patched():
        yield fake


@pytest.fixture
def env(workspace, create_user, jira):
    InstancePlugin.objects.create(plugin_id="jira", is_enabled=True)
    WorkspacePlugin.objects.create(
        workspace=workspace,
        plugin_id="jira",
        is_enabled=True,
        settings={"site_url": SITE, "email": EMAIL, "api_token": encrypt_data(TOKEN)},
    )
    project = make_project(workspace, create_user, "WEB")
    states = make_states(project)
    alice = make_user(workspace, email="alice@acme.com")
    add_member(project, alice)
    link = ProjectPluginLink.objects.create(
        workspace=workspace, project=project, plugin_id="jira", settings={"board_id": "1", "create_states": False}
    )
    return {"workspace": workspace, "project": project, "states": states, "alice": alice, "link": link, "jira": jira}


@contextmanager
def storage():
    with patch("plane.settings.storage.S3Storage.upload_file", return_value=True) as upload_file:
        yield MagicMock(upload_file=upload_file)


def run(link):
    with sync_pipeline(), storage() as store:
        result = sync_link(ProjectPluginLink.objects.select_related("project__workspace").get(pk=link.pk))
    result.storage = store
    return result


def set_settings(link, **settings):
    link.refresh_from_db()
    link.settings = {**link.settings, **settings}
    link.save()


def issue_for(env, external_id):
    mapping = ExternalObjectMap.objects.get(
        project=env["project"], plugin_id="jira", kind="work_item", external_id=external_id
    )
    return Issue.objects.get(pk=mapping.object_id)


def cursor(env):
    return ProjectPluginLink.objects.get(pk=env["link"].pk).cursor


def test_full_import(env):
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)
    assert result.created_count == 5

    epic, story, subtask, bug, legacy_epic = (issue_for(env, i) for i in ("100", "101", "102", "103", "200"))
    states = env["states"]

    # epics are fetched although the scrum board doesn't list them; parent and legacy Epic Link both work
    assert story.parent_id == epic.id
    assert subtask.parent_id == story.id
    assert bug.parent_id == legacy_epic.id
    assert epic.parent_id is None

    # fields
    assert story.name == "Pay with card" and story.priority == "high" and bug.priority == "urgent"
    assert str(story.start_date) == "2026-01-03" and str(story.target_date) == "2026-01-09"
    assert "<strong>Stripe</strong>" in story.description_html
    assert "&lt;script&gt;" in story.description_html and "<script>" not in story.description_html
    assert f'href="{SITE}/browse/WEB-101"' in story.description_html
    assert "Reporter: Carol" in story.description_html
    assert set(Label.objects.filter(project=env["project"]).values_list("name", flat=True)) == {"backend", "payments"}

    # statuses: same name, else the Jira category
    assert story.state_id == states["progress"].id
    assert subtask.state_id == states["done"].id
    assert bug.state_id == states["cancelled"].id
    assert epic.state_id == states["todo"].id

    # people: by email; a hidden email leaves the work item unassigned with a warning
    assert list(IssueAssignee.objects.filter(issue=story).values_list("assignee_id", flat=True)) == [env["alice"].id]
    assert not IssueAssignee.objects.filter(issue=bug).exists()
    assert any("WEB-103" in w and "Dave" in w and "hidden" in w for w in result.warnings)

    # sprint -> cycle (the active one)
    cycle = Cycle.objects.get(project=env["project"])
    assert (cycle.name, cycle.external_id) == ("Sprint 2", "2")
    assert cycle.start_date is not None and cycle.end_date is not None
    assert CycleIssue.objects.get(issue=story).cycle_id == cycle.id

    # comments: inline, and fetched page by page when Jira truncated them
    story_comments = {c.external_id: c for c in IssueComment.objects.filter(issue=story)}
    assert story_comments["5001"].actor_id == env["alice"].id and story_comments["5001"].comment_html == "<p>On it</p>"
    assert "<strong>Zed</strong> (via Jira)" in story_comments["5002"].comment_html
    assert IssueComment.objects.filter(issue=bug).count() == 3

    # attachment downloaded with redirect=false and stored
    asset = FileAsset.objects.get(issue=story)
    assert asset.attributes["name"] == "notes.txt" and asset.size == 5
    assert result.storage.upload_file.call_count == 1

    stored = cursor(env)
    assert stored["since"] and stored["fields"]["sprint"] == SPRINT
    assert stored["fields"]["story_points"][0] == POINTS
    assert set(stored["epics"]) == {"100", "200"}
    assert stored[engine.INITIAL_DONE] is True


def test_second_run_reads_only_changes(env):
    fake = env["jira"]
    run(env["link"])
    since = jira_importer.parse_datetime(cursor(env)["since"])
    fake.touch("102", summary="Write more tests")
    fake.calls.clear()

    result = run(env["link"])
    assert (result.created_count, result.updated_count) == (0, 1)
    assert issue_for(env, "102").name == "Write more tests"

    window = (since.replace(second=0, microsecond=0) - timedelta(minutes=1)).astimezone(ZoneInfo(fake.tz))
    assert f'updated >= "{window:%Y-%m-%d %H:%M}"' in fake.board_jql[-1]
    assert fake.board_jql[-1].endswith("ORDER BY updated ASC, key ASC")
    # one bulk read for the changed issue and one for the epic refresh; nothing for the unchanged ones
    assert fake.count("/bulkfetch") == 2

    third = run(env["link"])
    assert (third.created_count, third.updated_count) == (0, 0)


def test_jql_filter_is_added(env):
    set_settings(env["link"], jql_filter="issuetype != Bug ORDER BY Rank")
    run(env["link"])
    assert env["jira"].board_jql[0] == "(issuetype != Bug) ORDER BY updated ASC, key ASC"


def test_paged_import_resumes(env):
    with (
        patch.object(jira_importer, "PAGE_SIZE", 2),
        patch.object(jira_importer, "BULK_SIZE", 2),
        patch.object(engine, "MAX_BATCHES_PER_RUN", 1),
    ):
        first = run(env["link"])
        assert first.has_more
        runs = 1
        while ProjectPluginLink.objects.get(pk=env["link"].pk).cursor.get(engine.INITIAL_DONE) is not True:
            run(env["link"])
            runs += 1
            assert runs < 10
    assert Issue.objects.filter(project=env["project"]).count() == 5
    assert issue_for(env, "102").parent_id == issue_for(env, "101").id
    assert issue_for(env, "101").parent_id == issue_for(env, "100").id


def test_many_issues_in_the_same_minute(env):
    fake = env["jira"]
    moment = fake.tick(10)
    for n in range(7):
        fake.add(str(300 + n), f"WEB-{300 + n}", f"Bulk {n}", updated=moment)
    with patch.object(jira_importer, "PAGE_SIZE", 2), patch.object(jira_importer, "BULK_SIZE", 2):
        result = run(env["link"])
        assert not result.has_more
        assert Issue.objects.filter(project=env["project"]).count() == 12
        again = run(env["link"])
    assert again.created_count == 0 and not again.has_more


def test_epic_changes_are_picked_up(env):
    fake = env["jira"]
    run(env["link"])
    fake.touch("100", summary="Checkout v2")
    result = run(env["link"])
    assert result.updated_count == 1
    assert issue_for(env, "100").name == "Checkout v2"


def test_epics_as_modules(env):
    set_settings(env["link"], epic_mode="module")
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert set(Module.objects.filter(project=env["project"]).values_list("name", flat=True)) == {
        "Checkout",
        "Legacy epic",
    }
    story = issue_for(env, "101")
    assert story.parent_id is None
    assert ModuleIssue.objects.filter(issue=story, module__name="Checkout").exists()


def test_deleted_issues_are_archived(env):
    fake = env["jira"]
    set_settings(env["link"], archive_deleted=True)
    run(env["link"])
    assert "ids_checked_at" in cursor(env)
    del fake.issues["103"]
    fake.on_board.discard("103")
    # the last check was more than an hour ago
    ProjectPluginLink.objects.filter(pk=env["link"].pk).update(
        cursor={**cursor(env), "ids_checked_at": "2020-01-01T00:00:00+00:00"}
    )
    fake.board_jql.clear()

    result = run(env["link"])
    assert issue_for(env, "103").archived_at is not None
    assert result.details.get("archived") == 1
    # epics are not on the scrum board but still exist: not archived
    assert issue_for(env, "100").archived_at is None and issue_for(env, "200").archived_at is None
    assert "ORDER BY key ASC" in fake.board_jql[-1]

    # the deletion check runs at most every hour
    fake.board_jql.clear()
    run(env["link"])
    assert not any("ORDER BY key ASC" in jql for jql in fake.board_jql)


def test_no_deletion_check_when_disabled(env):
    run(env["link"])
    assert not any("ORDER BY key ASC" in jql for jql in env["jira"].board_jql)
    assert "ids_checked_at" not in cursor(env)


def test_rejected_credentials_mark_the_link(env):
    env["jira"].reject_auth = True
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_ERROR
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.status == ProjectPluginLink.STATUS_ERROR and "Check the credentials" in link.last_error
    assert Issue.objects.filter(project=env["project"]).count() == 0


def test_expired_page_token_starts_the_window_again(env):
    fake = env["jira"]
    run(env["link"])
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    window = jira_importer.JiraImporter.window_start(jira_importer.parse_datetime(link.cursor["since"]))
    link.cursor = {**link.cursor, "token": "expired", "token_window": window.isoformat()}
    link.save()
    original = fake.board_issues

    def board_issues(query):
        if query.get("nextPageToken") == "expired":
            return _response(400, {"errorMessages": ["Invalid token"]})
        return original(query)

    fake.board_issues = board_issues
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert "token" not in cursor(env)


def test_statuses_of_the_board(env):
    plugin = get_plugin("jira")
    importer = plugin.get_importer(plugin_context(plugin, env["link"]))
    statuses = [s.as_dict() for s in importer.list_statuses()]
    assert statuses == [
        {"id": "1", "name": "To Do", "category": "unstarted"},
        {"id": "3", "name": "In Progress", "category": "started"},
        {"id": "5", "name": "Done", "category": "completed"},
        {"id": "6", "name": "Won't Do", "category": "cancelled"},
        {"id": "77", "name": "Done", "category": ""},
    ]
    set_settings(env["link"], board_id="")
    env["link"].refresh_from_db()
    assert plugin.get_importer(plugin_context(plugin, env["link"])).list_statuses() == []


def test_the_board_columns_become_states(env):
    link = env["link"]
    link.refresh_from_db()
    link.settings = {k: v for k, v in link.settings.items() if k != "create_states"}  # no value: on
    link.save()
    result = run(link)
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)

    states = env["states"]
    created = list(
        State.objects.filter(project=env["project"], external_source="jira")
        .exclude(pk__in=[s.id for s in states.values()])
        .order_by("sequence")
    )
    # in the board's order; "Done" (5) and "In Progress" (3) are adopted, so the other "Done" (77) gets its own
    assert [(s.name, s.group, s.external_id) for s in created] == [
        ("To Do", "unstarted", "1"),
        ("Won't Do", "cancelled", "6"),
        ("Done (Jira)", "unstarted", "77"),
    ]
    assert State.objects.get(pk=states["progress"].id).external_id == "3"
    assert State.objects.get(pk=states["done"].id).external_id == "5"
    assert issue_for(env, "101").state_id == states["progress"].id
    assert issue_for(env, "103").state_id == created[1].id
    assert result.details["states_created"] == 3 and result.details["states_updated"] == 2


def test_status_map_is_used(env):
    set_settings(env["link"], status_map={"3": str(env["states"]["review"].id)})
    run(env["link"])
    assert issue_for(env, "101").state_id == env["states"]["review"].id


def test_fetch_items_reads_the_issues_and_their_epics(env):
    fake = env["jira"]
    plugin = get_plugin("jira")
    importer = plugin.get_importer(plugin_context(plugin, env["link"]))
    fake.calls.clear()
    items = importer.fetch_items(["101", "103", "999"])
    # the missing issue is left out; the epics they belong to come first (never imported yet)
    assert [i.external_id for i in items] == ["100", "200", "101", "103"]
    assert [i.is_epic for i in items] == [True, True, False, False]
    story, bug = items[2], items[3]
    assert story.epic_external_id == "100" and bug.epic_external_id == "200"
    assert story.description_html and story.attachments and len(bug.comments) == 3
    assert fake.count("/bulkfetch") == 2
    # the epics stay known to the incremental fetch of the same run
    batch = importer.fetch_changes({})
    assert set(batch.cursor["epics"]) == {"100", "200"}

    # more than 100 ids: one bulk read per 100
    fake.calls.clear()
    items = plugin.get_importer(plugin_context(plugin, env["link"])).fetch_items(
        ["102"] + [str(5000 + n) for n in range(149)]
    )
    assert [i.external_id for i in items] == ["102"]
    assert fake.count("/bulkfetch") == 2


def test_failed_issues_are_retried_with_a_bulk_read(env):
    original = engine._Run.process_item

    def flaky(self, item, importer):
        if item.external_id == "103":
            raise ValueError("boom")
        return original(self, item, importer)

    with patch.object(engine._Run, "process_item", flaky):
        first = run(env["link"])
    assert first.status == PluginSyncRun.STATUS_PARTIAL
    assert cursor(env)[engine.RETRY] == {"103": 1}

    # 103 did not change in Jira (the incremental read skips it): only the retry reads it again
    second = run(env["link"])
    assert second.status == PluginSyncRun.STATUS_SUCCESS, second.errors
    assert second.created_count == 1 and second.details["retried"] == 1
    assert engine.RETRY not in cursor(env)
    bug = issue_for(env, "103")
    assert bug.parent_id == issue_for(env, "200").id
    assert IssueComment.objects.filter(issue=bug).count() == 3
