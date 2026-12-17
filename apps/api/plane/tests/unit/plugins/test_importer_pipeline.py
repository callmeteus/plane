# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The whole import pipeline, driven by the built-in example plugin (plane.plugins.example)."""

import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from plane.db.models import (
    Cycle,
    CycleIssue,
    ExternalObjectMap,
    FileAsset,
    InstancePlugin,
    Issue,
    IssueActivity,
    IssueAssignee,
    IssueComment,
    IssueLabel,
    Label,
    Module,
    ModuleIssue,
    PluginSyncRun,
    ProjectMember,
    ProjectPluginLink,
    State,
    WorkspaceMember,
    WorkspacePlugin,
)
from plane.license.utils.encryption import encrypt_data
from plane.plugins.importer import engine
from plane.plugins.importer.engine import get_plugin_bot, sync_link
from plane.plugins.registry import get_plugin
from plane.tests.automation_helpers import add_member, make_project, make_states, make_user, sync_pipeline
from plane.utils.automation.events import build_activity_events

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

BIG = 30 * 1024 * 1024


def base_data():
    return {
        "statuses": [
            {"id": "s1", "name": "To Do", "category": "unstarted"},
            {"id": "s2", "name": "In Progress", "category": "started"},
            {"id": "s3", "name": "Weird", "category": ""},
        ],
        "items": [
            {
                "id": "1",
                "key": "EX-1",
                "title": "Login page",
                "updated_at": "2026-01-01T10:00:00Z",
                "status_id": "s2",
                "status_name": "In Progress",
                "priority": "high",
                "assignees": ["alice@example.com", "carol@nowhere.com", "bob@example.com"],
                "reporter": "carol@nowhere.com",
                "reporter_name": "Carol",
                "labels": ["bug", "Backend"],
                "parent": "3",
                "sprint": {"id": "sp1", "name": "Sprint 1", "start": "2026-01-01", "end": "2026-01-14"},
                "start_date": "2026-01-02",
                "due_date": "2026-01-10",
                "description_html": "<p>Build it</p>",
                "comments": [
                    {
                        "id": "c1",
                        "author_email": "alice@example.com",
                        "author_name": "Alice",
                        "body_html": "<p>On it</p>",
                    },
                    {"id": "c2", "author_email": "zed@nowhere.com", "author_name": "Zed", "body_html": "<p>Hi</p>"},
                ],
                "attachments": [
                    {"id": "f1", "filename": "notes.txt", "mime": "text/plain", "content": "hello"},
                    {"id": "f2", "filename": "huge.zip", "mime": "application/zip", "content": "x", "size": BIG},
                    {"id": "f3", "filename": "broken.txt", "mime": "text/plain", "content": "x", "fail_download": True},
                ],
            },
            {
                "id": "2",
                "key": "EX-2",
                "title": "Auth epic",
                "updated_at": "2026-01-01T11:00:00Z",
                "status_id": "s3",
                "status_name": "Weird",
                "is_epic": True,
            },
            {
                "id": "3",
                "key": "EX-3",
                "title": "Auth backend",
                "updated_at": "2026-01-01T12:00:00Z",
                "status_id": "s1",
                "status_name": "To Do",
                "epic": "2",
            },
        ],
    }


@pytest.fixture
def env(workspace, create_user):
    InstancePlugin.objects.create(plugin_id="example", is_enabled=True)
    WorkspacePlugin.objects.create(
        workspace=workspace, plugin_id="example", is_enabled=True, settings={"api_token": encrypt_data("token")}
    )
    project = make_project(workspace, create_user, "EX")
    states = make_states(project)
    alice = make_user(workspace, email="alice@example.com")
    add_member(project, alice)
    bob = make_user(workspace, email="bob@example.com")  # workspace member, not in the project
    link = ProjectPluginLink.objects.create(
        workspace=workspace,
        project=project,
        plugin_id="example",
        settings={
            "board": "board-1",
            "data": json.dumps(base_data()),
            "status_map": {"s1": str(states["todo"].id)},
            # the tests of the status resolution on its own; the states created from the statuses: test_states_*
            "create_states": False,
        },
    )
    return {"workspace": workspace, "project": project, "states": states, "alice": alice, "bob": bob, "link": link}


def set_data(link, data, **settings):
    link.refresh_from_db()
    link.settings = {**link.settings, "data": json.dumps(data), **settings}
    link.save()


@contextmanager
def storage():
    with patch("plane.settings.storage.S3Storage.upload_file", return_value=True) as upload_file:
        store = MagicMock(upload_file=upload_file)
        yield store


def run(link, trigger=PluginSyncRun.TRIGGER_SCHEDULED, heartbeat=None):
    with sync_pipeline() as mocks, storage() as store:
        result = sync_link(
            ProjectPluginLink.objects.select_related("project__workspace").get(pk=link.pk), trigger, heartbeat=heartbeat
        )
    result.mocks = mocks
    result.storage = store
    return result


def issue_for(env, external_id):
    mapping = ExternalObjectMap.objects.get(
        project=env["project"], plugin_id="example", kind="work_item", external_id=external_id
    )
    return Issue.objects.get(pk=mapping.object_id)


def test_full_import(env):
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert (result.created_count, result.updated_count) == (3, 0)

    one, two, three = (issue_for(env, i) for i in ("1", "2", "3"))
    bot = get_plugin_bot(env["workspace"].id, get_plugin("example"))
    assert bot.is_bot and bot.display_name == "Example"
    assert not WorkspaceMember.objects.filter(member=bot).exists()
    assert not ProjectMember.objects.filter(member=bot).exists()
    assert one.created_by_id == bot.id
    assert (one.external_source, one.external_id) == ("example", "1")

    # status: by name, by status_map, unmapped -> default state with a warning
    assert one.state_id == env["states"]["progress"].id
    assert three.state_id == env["states"]["todo"].id
    assert two.state_id == env["states"]["todo"].id  # the default state
    assert any('"Weird" is not mapped' in w for w in result.warnings)

    # people: only project members are assigned; the rest are warned about
    assert set(IssueAssignee.objects.filter(issue=one).values_list("assignee_id", flat=True)) == {env["alice"].id}
    assert any("carol@nowhere.com is not a member of this workspace" in w for w in result.warnings)
    assert any("bob@example.com is not a member of this project" in w for w in result.warnings)
    assert "Reporter: Carol" in one.description_html and "EX-1" in one.description_html
    assert one.priority == "high" and str(one.start_date) == "2026-01-02" and str(one.target_date) == "2026-01-10"

    # labels created on demand
    assert set(Label.objects.filter(project=env["project"]).values_list("name", flat=True)) == {"bug", "Backend"}
    assert IssueLabel.objects.filter(issue=one).count() == 2

    # parents resolved after the batch (1's parent comes later); the epic is 3's parent (epic_mode=parent)
    assert one.parent_id == three.id
    assert three.parent_id == two.id

    # sprint -> cycle
    cycle = Cycle.objects.get(project=env["project"])
    assert cycle.name == "Sprint 1" and cycle.external_id == "sp1"
    assert CycleIssue.objects.get(issue=one).cycle_id == cycle.id

    # comments: the member's own, and the bot with an author heading
    comments = {c.external_id: c for c in IssueComment.objects.filter(issue=one)}
    assert comments["c1"].actor_id == env["alice"].id and comments["c1"].comment_html == "<p>On it</p>"
    assert comments["c2"].actor_id == bot.id and "<strong>Zed</strong> (via Example)" in comments["c2"].comment_html

    # attachments: stored like uploads; too large / failing downloads are skipped with a warning
    asset = FileAsset.objects.get(issue=one)
    assert asset.entity_type == FileAsset.EntityTypeContext.ISSUE_ATTACHMENT and asset.is_uploaded
    assert asset.attributes["name"] == "notes.txt" and asset.size == 5
    assert result.storage.upload_file.call_count == 1
    assert any("huge.zip" in w for w in result.warnings)
    assert any("broken.txt could not be downloaded" in w for w in result.warnings)

    # activity marked as coming from the plugin
    created = IssueActivity.objects.get(issue=one, verb="created", field__isnull=True)
    assert created.automation["plugin_id"] == "example"
    assert created.automation["url"] == "https://example.com/browse/EX-1"
    # first import: no notifications
    assert all(call.kwargs["notification"] is False for call in result.mocks["issue_activity"].call_args_list)

    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.status == ProjectPluginLink.STATUS_SUCCESS and link.last_sync_at is not None
    assert link.cursor["since"] == "2026-01-01T12:00:00Z" and link.cursor[engine.INITIAL_DONE] is True
    assert link.next_sync_at > timezone.now()


def test_second_run_is_idempotent(env):
    run(env["link"])
    second = run(env["link"])
    assert (second.created_count, second.updated_count) == (0, 0)
    assert Issue.objects.filter(project=env["project"]).count() == 3
    assert IssueComment.objects.count() == 2 and FileAsset.objects.count() == 1 and Cycle.objects.count() == 1


def test_changes_update_the_work_item_and_notify(env):
    run(env["link"])
    data = base_data()
    item = data["items"][0]
    item.update(title="Login page v2", status_id="s1", status_name="To Do", updated_at="2026-02-01T10:00:00Z")
    item["comments"][0]["body_html"] = "<p>Done</p>"
    set_data(env["link"], data)

    result = run(env["link"])
    assert (result.created_count, result.updated_count) == (0, 1)
    one = issue_for(env, "1")
    assert one.name == "Login page v2" and one.state_id == env["states"]["todo"].id
    assert IssueComment.objects.get(external_id="c1").comment_html == "<p>Done</p>"
    activity = IssueActivity.objects.filter(issue=one, field="name").first()
    assert activity is not None and activity.automation["plugin_id"] == "example"
    assert any(call.kwargs["notification"] for call in result.mocks["issue_activity"].call_args_list)


def test_paged_import_resumes_from_the_cursor(env):
    set_data(env["link"], base_data(), page_size=1)
    with patch.object(engine, "MAX_BATCHES_PER_RUN", 2):
        first = run(env["link"])
        assert first.has_more and first.created_count == 2
        link = ProjectPluginLink.objects.get(pk=env["link"].pk)
        assert link.cursor == {"since": "", "offset": 2, engine.PENDING_PARENTS: {"1": "3"}}
        assert link.next_sync_at <= timezone.now()
        second = run(env["link"])
    assert not second.has_more and second.created_count == 1
    assert issue_for(env, "1").parent_id == issue_for(env, "3").id
    assert engine.PENDING_PARENTS not in ProjectPluginLink.objects.get(pk=env["link"].pk).cursor


def test_epics_as_modules(env):
    set_data(env["link"], base_data(), epic_mode="module")
    result = run(env["link"])
    assert result.created_count == 2
    module = Module.objects.get(project=env["project"])
    assert module.name == "Auth epic"
    three = issue_for(env, "3")
    assert three.parent_id is None
    assert ModuleIssue.objects.filter(issue=three, module=module).exists()


def test_deleted_items_are_archived_only_when_enabled(env):
    run(env["link"])
    data = base_data()
    data["existing_ids"] = ["2", "3"]
    set_data(env["link"], data)
    run(env["link"])
    assert issue_for(env, "1").archived_at is None

    set_data(env["link"], data, archive_deleted=True)
    result = run(env["link"])
    assert issue_for(env, "1").archived_at is not None
    assert result.details.get("archived") == 1

    data = base_data()
    data["items"][1].update(deleted=True, updated_at="2026-03-01T00:00:00Z")
    set_data(env["link"], data, archive_deleted=True)
    run(env["link"])
    assert issue_for(env, "2").archived_at is not None


def test_auth_error_marks_the_link(env):
    WorkspacePlugin.objects.filter(workspace=env["workspace"]).update(settings={"api_token": encrypt_data("expired")})
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_ERROR
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.status == ProjectPluginLink.STATUS_ERROR
    assert "Check the credentials" in link.last_error
    assert Issue.objects.filter(project=env["project"]).count() == 0


def test_item_errors_make_a_partial_run(env):
    original = engine._Run.process_item

    def flaky(self, item, importer):
        if item.external_id == "2":
            raise ValueError("boom")
        return original(self, item, importer)

    with patch.object(engine._Run, "process_item", flaky):
        result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_PARTIAL
    assert result.failed_count == 1 and result.errors[0] == {"external_id": "2", "message": "boom"}
    assert ProjectPluginLink.objects.get(pk=env["link"].pk).status == ProjectPluginLink.STATUS_PARTIAL


@contextmanager
def failing(*external_ids):
    original = engine._Run.process_item

    def flaky(self, item, importer):
        if item.external_id in external_ids:
            raise ValueError("boom")
        return original(self, item, importer)

    with patch.object(engine._Run, "process_item", flaky):
        yield


@contextmanager
def spy_fetch_items():
    from plane.plugins.example.importer import ExampleImporter

    calls = []
    original = ExampleImporter.fetch_items

    def fetch_items(self, external_ids):
        calls.append(list(external_ids))
        return original(self, external_ids)

    with patch.object(ExampleImporter, "fetch_items", fetch_items):
        yield calls


def link_cursor(env):
    return ProjectPluginLink.objects.get(pk=env["link"].pk).cursor


def test_a_failed_item_is_retried_on_the_next_run(env):
    with failing("2"):
        first = run(env["link"])
    assert first.status == PluginSyncRun.STATUS_PARTIAL
    cursor = link_cursor(env)
    assert cursor[engine.RETRY] == {"2": 1}
    # the page moved on: item 2 is not a change any more
    assert cursor["since"] == "2026-01-01T12:00:00Z"
    assert engine.PENDING_PARENTS in cursor  # 3 waits for its epic

    with spy_fetch_items() as calls:
        second = run(env["link"])
    assert calls == [["2"]]
    assert second.status == PluginSyncRun.STATUS_SUCCESS, second.errors
    assert second.created_count == 1 and second.details["retried"] == 1
    cursor = link_cursor(env)
    assert engine.RETRY not in cursor and engine.PENDING_PARENTS not in cursor
    assert issue_for(env, "3").parent_id == issue_for(env, "2").id

    with spy_fetch_items() as calls:
        third = run(env["link"])
    assert calls == [] and third.created_count == 0


def test_an_item_failing_three_times_is_dropped_with_a_warning(env):
    with failing("2"), spy_fetch_items() as calls:
        runs = []
        for expected in ({"2": 1}, {"2": 2}, None):
            runs.append(run(env["link"]))
            assert link_cursor(env).get(engine.RETRY) == expected
        fourth = run(env["link"])
    assert calls == [["2"], ["2"]]
    assert [r.failed_count for r in runs] == [1, 1, 1] and fourth.failed_count == 0
    assert not any("gave up" in w.lower() for r in runs[:2] for w in r.warnings)
    assert "Gave up on EX-2 after 3 attempts" in " ".join(runs[2].warnings)
    assert engine.RETRY not in link_cursor(env)
    assert not ExternalObjectMap.objects.filter(project=env["project"], external_id="2").exists()


def test_the_attempts_are_counted_per_run(env):
    with failing("2"):
        run(env["link"])
        assert link_cursor(env)[engine.RETRY] == {"2": 1}
        # it changes in the source too: fetched by the retry and in the page, failing twice in the same run
        data = base_data()
        data["items"][1]["updated_at"] = "2026-02-01T00:00:00Z"
        set_data(env["link"], data)
        second = run(env["link"])
    assert second.failed_count == 2
    assert link_cursor(env)[engine.RETRY] == {"2": 2}


def test_items_deleted_in_the_source_leave_the_retry_list(env):
    with failing("2"):
        run(env["link"])
    data = base_data()
    del data["items"][1]
    set_data(env["link"], data)
    with spy_fetch_items() as calls:
        result = run(env["link"])
    assert calls == [["2"]]
    assert result.status == PluginSyncRun.STATUS_SUCCESS and result.created_count == 0
    assert engine.RETRY not in link_cursor(env)


def test_a_failed_retry_fetch_counts_as_an_attempt(env):
    from plane.plugins.base import PluginError
    from plane.plugins.example.importer import ExampleImporter

    with failing("2"):
        run(env["link"])

    def broken(self, external_ids):
        raise PluginError("HTTP 500")

    with patch.object(ExampleImporter, "fetch_items", broken):
        result = run(env["link"])
    assert "Could not fetch the work items to retry: HTTP 500" in result.warnings
    assert link_cursor(env)[engine.RETRY] == {"2": 2}


def test_importers_without_fetch_items_keep_working(env):
    from plane.plugins.example.importer import ExampleImporter
    from plane.plugins.importer import Importer

    with patch.object(ExampleImporter, "fetch_items", Importer.fetch_items):
        assert not engine.supports_fetch_items(ExampleImporter(None))
        with failing("2"):
            first = run(env["link"])
        assert first.status == PluginSyncRun.STATUS_PARTIAL
        warnings = [w for w in first.warnings if "only imported again when they change" in w]
        assert warnings == ["1 work item(s) that failed are only imported again when they change in the source: 2."]
        assert engine.RETRY not in link_cursor(env)

        # like before: nothing changed, so nothing is imported again
        second = run(env["link"])
        assert second.status == PluginSyncRun.STATUS_SUCCESS and second.created_count == 0
        assert not any("only imported again" in w for w in second.warnings)

        # a retry list left by a version of the plugin that had fetch_items: dropped with the warning
        ProjectPluginLink.objects.filter(pk=env["link"].pk).update(cursor={**link_cursor(env), engine.RETRY: {"2": 1}})
        third = run(env["link"])
        assert any("only imported again" in w and ": 2." in w for w in third.warnings)
        assert engine.RETRY not in link_cursor(env)

        # it changes in the source: imported
        data = base_data()
        data["items"][1]["updated_at"] = "2026-02-01T00:00:00Z"
        set_data(env["link"], data)
        fourth = run(env["link"])
    assert fourth.created_count == 1


def test_work_items_deleted_in_plane_are_not_recreated(env):
    run(env["link"])
    with patch("celery.app.task.Task.delay"):
        issue_for(env, "2").delete()
    data = base_data()
    data["items"][1]["updated_at"] = "2026-05-01T00:00:00Z"
    set_data(env["link"], data)
    result = run(env["link"])
    assert result.created_count == 0
    assert Issue.objects.filter(project=env["project"]).count() == 2


def test_relinking_does_not_duplicate(env):
    run(env["link"])
    settings = env["link"].settings
    ProjectPluginLink.objects.filter(pk=env["link"].pk).delete()
    link = ProjectPluginLink.objects.create(
        workspace=env["workspace"], project=env["project"], plugin_id="example", settings=settings
    )
    result = run(link)
    assert result.created_count == 0
    assert Issue.objects.filter(project=env["project"]).count() == 3


def test_item_warnings_are_added_to_the_run(env):
    data = base_data()
    data["items"][1]["warnings"] = ["EX-2: the assignee's email is hidden."]
    set_data(env["link"], data)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS
    assert "EX-2: the assignee's email is hidden." in result.warnings


def test_disabled_plugin_skips(env):
    WorkspacePlugin.objects.filter(workspace=env["workspace"]).update(is_enabled=False)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SKIPPED


def test_imported_changes_emit_integration_events():
    activity = MagicMock(field="state", old_identifier="a", new_identifier="b", issue_id="i", verb="updated")
    marker = {"plugin_id": "jira", "plugin_name": "Jira", "url": "https://x.atlassian.net/browse/A-1"}
    events = build_activity_events("issue.activity.updated", "i", "p", "w", "bot", [activity], integration=marker)
    assert events[0]["origin"] == "integration"
    assert events[0]["depth"] == 0
    assert events[0]["integration"]["plugin_id"] == "jira"
    created = build_activity_events("issue.activity.created", "i", "p", "w", "bot", [], integration=marker)
    assert created[0]["origin"] == "integration"
    assert build_activity_events("issue.activity.created", "i", "p", "w", "u", [])[0]["origin"] == "user"


def test_issue_detail_exposes_the_external_source(env, session_client):
    run(env["link"])
    one = issue_for(env, "1")
    url = f"/api/workspaces/{env['workspace'].slug}/projects/{env['project'].id}/issues/{one.id}/"
    with patch("celery.app.task.Task.delay"):
        response = session_client.get(url)
    assert response.status_code == 200, response.data
    assert response.data["external_source"] == {
        "plugin": "example",
        "plugin_name": "Example",
        "key": "EX-1",
        "url": "https://example.com/browse/EX-1",
    }
    other = Issue.objects.create(name="Local", project=env["project"], workspace=env["workspace"])
    response = session_client.get(
        f"/api/workspaces/{env['workspace'].slug}/projects/{env['project'].id}/issues/{other.id}/"
    )
    assert response.data["external_source"] is None


# --------------------------------------------------------------------------------------------------------------
# Instance options (God Mode)
# --------------------------------------------------------------------------------------------------------------


def set_instance_options(**options):
    InstancePlugin.objects.filter(plugin_id="example").update(settings=options)


def test_instance_options_default_to_importing_everything(env):
    result = run(env["link"])
    assert IssueComment.objects.count() == 2 and FileAsset.objects.count() == 1
    assert any("huge.zip is larger than 25 MB" in w for w in result.warnings)


def test_comments_are_not_imported_when_the_instance_turns_them_off(env):
    set_instance_options(import_comments=False)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert IssueComment.objects.count() == 0
    assert FileAsset.objects.count() == 1  # attachments still on


def test_attachments_are_not_imported_when_the_instance_turns_them_off(env):
    set_instance_options(import_attachments=False)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert FileAsset.objects.count() == 0 and result.storage.upload_file.call_count == 0
    assert not any("huge.zip" in w or "broken.txt" in w for w in result.warnings)
    assert IssueComment.objects.count() == 2


def test_the_instance_sets_the_largest_attachment(env):
    set_instance_options(max_attachment_size_mb=100)
    result = run(env["link"])
    # huge.zip (30 MB) is now within the limit
    assert {a.attributes["name"] for a in FileAsset.objects.all()} == {"notes.txt", "huge.zip"}
    assert not any("huge.zip" in w for w in result.warnings)


def test_a_smaller_attachment_limit_skips_files(env):
    data = base_data()
    data["items"][0]["attachments"] = [
        {"id": "f9", "filename": "two-mb.txt", "mime": "text/plain", "content": "x", "size": 2 * 1024 * 1024}
    ]
    set_data(env["link"], data)
    set_instance_options(max_attachment_size_mb=1)
    result = run(env["link"])
    assert FileAsset.objects.count() == 0
    assert any("two-mb.txt is larger than 1 MB" in w for w in result.warnings)


def test_links_without_an_interval_use_the_instance_default(env):
    set_instance_options(default_sync_interval_minutes=60)
    before = timezone.now()
    run(env["link"])
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.sync_interval_minutes == 60
    assert link.next_sync_at >= before + timedelta(minutes=59)


def test_a_link_interval_wins_over_the_instance_default(env):
    set_instance_options(default_sync_interval_minutes=60)
    set_data(env["link"], base_data(), sync_interval_minutes=30)
    run(env["link"])
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.sync_interval_minutes == 30
    assert link.next_sync_at < timezone.now() + timedelta(minutes=31)


def test_importers_get_the_instance_settings(env):
    set_instance_options(max_attachment_size_mb=3)
    link = ProjectPluginLink.objects.select_related("project__workspace").get(pk=env["link"].pk)
    context = engine.plugin_context(get_plugin("example"), link)
    assert context.instance_settings["max_attachment_size_mb"] == 3
    assert context.instance_settings["import_comments"] is True  # default filled in
    importer = get_plugin("example").get_importer(context)
    assert importer.attachment_max_bytes == 3 * 1024 * 1024


# ----------------------------------------------------------------------------------------------------------
# Heartbeat
# ----------------------------------------------------------------------------------------------------------


def test_the_heartbeat_is_called_for_every_page_item_and_download(env):
    beats = []
    result = run(env["link"], heartbeat=lambda: beats.append(1))
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    # 1 page + 3 items + the downloads of EX-1 (notes.txt, broken.txt; huge.zip is skipped by size)
    assert len(beats) >= 1 + 3 + 2


def test_a_run_another_run_took_over_stops_and_leaves_the_link_alone(env):
    calls = []

    def heartbeat():
        calls.append(1)
        if len(calls) == 2:  # page fetched, then the first item
            raise engine.SyncInterrupted("Stopped: another sync of this link started.")

    result = run(env["link"], heartbeat=heartbeat)
    assert result.status == PluginSyncRun.STATUS_ERROR
    assert result.finished_at is not None
    assert result.errors[-1] == {"external_id": None, "message": "Stopped: another sync of this link started."}
    # not an item failure: nothing imported, nothing queued for retry
    assert result.failed_count == 0
    assert not ExternalObjectMap.objects.filter(project=env["project"], kind="work_item").exists()
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    # status, cursor and next sync belong to the run that took over
    assert link.last_sync_at is None
    assert not (link.cursor or {}).get("_retry")


def test_interrupted_downloads_roll_the_item_back(env):
    calls = []

    def heartbeat():
        calls.append(1)
        if len(calls) == 3:  # page, EX-1, then its first download
            raise engine.SyncInterrupted("Stopped.")

    result = run(env["link"], heartbeat=heartbeat)
    assert result.status == PluginSyncRun.STATUS_ERROR
    assert not Issue.objects.filter(project=env["project"]).exists()
    assert FileAsset.objects.count() == 0


# ----------------------------------------------------------------------------------------------------------
# States created from the source's statuses (link option create_states)
# ----------------------------------------------------------------------------------------------------------

STATUSES = [
    {"id": "s1", "name": "To Do", "category": "unstarted"},  # mapped by the link's status_map
    {"id": "s2", "name": "in progress", "category": "started"},  # an existing state of the same name: adopted
    {"id": "s4", "name": "Em revisão", "category": "started"},
    {"id": "s5", "name": "Homologação", "category": "started"},
    {"id": "s6", "name": "Bloqueado", "category": ""},  # no category: unstarted
    {"id": "s3", "name": "Weird", "category": "completed"},
]


def states_data(statuses=None):
    data = base_data()
    data["statuses"] = [dict(s) for s in (STATUSES if statuses is None else statuses)]
    return data


def with_states(env, data=None, **settings):
    """The link without a ``create_states`` value (like the links saved before the option existed: on)."""
    link = env["link"]
    link.refresh_from_db()
    link.settings = {
        **{k: v for k, v in link.settings.items() if k != "create_states"},
        "data": json.dumps(data or states_data()),
        **settings,
    }
    link.save()


def new_states(env):
    """The states created by the import, in the project's order."""
    return list(
        State.objects.filter(project=env["project"], external_source="example")
        .exclude(pk__in=[s.id for s in env["states"].values()])
        .order_by("sequence")
    )


def test_states_are_created_from_the_statuses_in_the_board_order(env):
    last = max(s.sequence for s in env["states"].values())
    with_states(env)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors

    new = new_states(env)
    assert [(s.name, s.group, s.external_id) for s in new] == [
        ("Em revisão", "started", "s4"),
        ("Homologação", "started", "s5"),
        ("Bloqueado", "unstarted", "s6"),
        ("Weird", "completed", "s3"),
    ]
    assert all(s.sequence > last and s.color in engine.STATE_COLORS[s.group] for s in new)
    assert result.details["states_created"] == 4 and result.details["states_updated"] == 1
    assert "Created 4 state(s) from the statuses of Example: Em revisão, Homologação, Bloqueado, Weird." in (
        result.warnings
    )
    # the state of the same name is adopted (its name is kept); the mapped status gets no state
    progress = State.objects.get(pk=env["states"]["progress"].id)
    assert (progress.name, progress.external_source, progress.external_id) == ("In Progress", "example", "s2")
    assert not State.objects.filter(project=env["project"], name="To Do").exists()

    # the work items are in them
    assert issue_for(env, "2").state_id == new[3].id
    assert issue_for(env, "1").state_id == progress.id
    assert issue_for(env, "3").state_id == env["states"]["todo"].id
    assert not any("is not mapped" in w for w in result.warnings)
    # nothing was imported before the states: no refresh
    assert engine.REFRESH_STATES not in link_cursor(env)

    second = run(env["link"])
    assert "states_created" not in second.details and "states_updated" not in second.details
    assert len(new_states(env)) == 4


def test_states_of_the_same_name_are_adopted(env):
    State.all_state_objects.create(
        name="Triage", color="#4E5355", group="triage", is_triage=True, project=env["project"]
    )
    done = env["states"]["done"]
    State.objects.filter(pk=done.id).update(external_source="jira", external_id="10")
    statuses = [
        {"id": "x1", "name": "IN REVIEW", "category": "started"},
        {"id": "x2", "name": "Triage", "category": "backlog"},  # triage states are never adopted
        {"id": "x3", "name": "Done", "category": "completed"},  # imported from another source: used by name
        {"id": "x4", "name": "in review", "category": "started"},  # the state of the name belongs to x1 now
    ]
    with_states(env, states_data(statuses))
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors

    review = State.objects.get(pk=env["states"]["review"].id)
    assert (review.name, review.external_source, review.external_id) == ("In Review", "example", "x1")
    assert [(s.name, s.group, s.external_id) for s in new_states(env)] == [
        ("Triage (Example)", "backlog", "x2"),
        ("in review (Example)", "started", "x4"),
    ]
    done.refresh_from_db()
    assert (done.name, done.external_source, done.external_id) == ("Done", "jira", "10")
    assert result.details["states_updated"] == 1 and result.details["states_created"] == 2


def test_states_deleted_in_plane_are_not_recreated(env):
    with_states(env)
    run(env["link"])
    weird = State.objects.get(project=env["project"], external_id="s3")
    State.all_state_objects.filter(pk=weird.pk).update(deleted_at=timezone.now())

    data = states_data()
    data["items"][1].update(title="Auth epic v2", updated_at="2026-02-01T00:00:00Z")
    with_states(env, data)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert "states_created" not in result.details
    assert not State.objects.filter(project=env["project"], name="Weird").exists()
    # the status resolves like before the option: no category, so the default state
    assert issue_for(env, "2").state_id == env["states"]["todo"].id


def test_states_follow_the_statuses_renamed_in_the_source(env):
    with_states(env)
    run(env["link"])
    weird = State.objects.get(project=env["project"], external_id="s3")

    def rename(name):
        statuses = [dict(s) for s in STATUSES]
        statuses[-1]["name"] = name
        with_states(env, states_data(statuses))
        return run(env["link"])

    result = rename("Odd")
    weird.refresh_from_db()
    assert (weird.name, weird.slug) == ("Odd", "odd")
    assert result.details["states_updated"] == 1 and "states_created" not in result.details

    # renamed in Plane only: kept
    State.objects.filter(pk=weird.pk).update(name="Strange")
    result = run(env["link"])
    weird.refresh_from_db()
    assert weird.name == "Strange" and "states_updated" not in result.details

    # another state has the new name: not renamed, with a warning
    result = rename("Done")
    weird.refresh_from_db()
    assert weird.name == "Strange"
    assert any('was renamed to "Done"' in w and '"Strange" was not renamed' in w for w in result.warnings)
    assert "states_created" not in result.details and "states_updated" not in result.details


def test_the_status_map_wins_over_the_states(env):
    todo, done = env["states"]["todo"], env["states"]["done"]
    # a mapping to a state that does not exist does not count
    status_map = {"s1": str(todo.id), "Weird": str(done.id), "s4": "00000000-0000-0000-0000-000000000000"}
    with_states(env, status_map=status_map)
    result = run(env["link"])
    assert [s.name for s in new_states(env)] == ["Em revisão", "Homologação", "Bloqueado"]
    assert result.details["states_created"] == 3
    assert issue_for(env, "2").state_id == done.id

    # mapped after its state was created: the mapping wins
    with_states(env, status_map={"s1": str(todo.id)})
    run(env["link"])
    weird = State.objects.get(project=env["project"], external_id="s3")
    assert issue_for(env, "2").state_id == weird.id
    data = states_data()
    data["items"][1].update(title="Auth epic v2", updated_at="2026-02-01T00:00:00Z")
    with_states(env, data, status_map={"s1": str(todo.id), "s3": str(env["states"]["cancelled"].id)})
    run(env["link"])
    assert issue_for(env, "2").state_id == env["states"]["cancelled"].id


def test_no_states_are_created_when_the_option_is_off(env):
    set_data(env["link"], states_data())  # the fixture's link has create_states off
    before = State.all_state_objects.filter(project=env["project"]).count()
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert State.all_state_objects.filter(project=env["project"]).count() == before
    assert not State.objects.filter(project=env["project"], external_source="example").exists()
    assert "states_created" not in result.details
    assert issue_for(env, "2").state_id == env["states"]["todo"].id
    assert any('"Weird" is not mapped' in w for w in result.warnings)
    assert engine.STATUS_NAMES not in link_cursor(env)


def test_work_items_imported_before_move_to_the_new_states(env):
    todo, done = env["states"]["todo"], env["states"]["done"]
    set_data(env["link"], states_data())
    run(env["link"])  # before the option: squashed into the existing states
    assert issue_for(env, "2").state_id == todo.id
    # moved by hand in Plane; its status resolves to a state that already existed, so the refresh leaves it alone
    Issue.objects.filter(pk=issue_for(env, "1").pk).update(state_id=done.id)

    with_states(env, page_size=1)
    with patch.object(engine, "MAX_BATCHES_PER_RUN", 1):
        first = run(env["link"])
        assert first.status == PluginSyncRun.STATUS_SUCCESS, first.errors
        assert first.has_more and first.details["states_created"] == 4
        assert any("read again from the source" in w for w in first.warnings)
        cursor = link_cursor(env)
        # back to a full import (page 1 of 3), the reserved keys kept
        assert cursor["offset"] == 1 and cursor["since"] == ""
        assert cursor[engine.INITIAL_DONE] is True
        assert cursor[engine.REFRESH_STATES] == [str(s.id) for s in new_states(env)]
        assert issue_for(env, "1").state_id == done.id

        second = run(env["link"])
        weird = State.objects.get(project=env["project"], external_id="s3")
        assert issue_for(env, "2").state_id == weird.id
        assert second.updated_count == 1 and second.details["states_reresolved"] == 1
        calls = second.mocks["issue_activity"].call_args_list
        assert calls and all(call.kwargs["notification"] is False for call in calls)

        third = run(env["link"])
    assert not third.has_more
    cursor = link_cursor(env)
    assert engine.REFRESH_STATES not in cursor and cursor["since"] == "2026-01-01T12:00:00Z"
    assert issue_for(env, "3").state_id == todo.id and issue_for(env, "1").state_id == done.id

    fourth = run(env["link"])
    assert (fourth.created_count, fourth.updated_count) == (0, 0) and "states_created" not in fourth.details


def test_a_failure_reading_the_statuses_is_a_warning(env):
    from plane.plugins.base import PluginError
    from plane.plugins.example.importer import ExampleImporter

    def broken(self):
        raise PluginError("HTTP 500")

    with_states(env)
    with patch.object(ExampleImporter, "list_statuses", broken):
        result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert "Could not read the statuses of Example to create the states: HTTP 500" in result.warnings
    assert result.created_count == 3 and not new_states(env)
    assert issue_for(env, "2").state_id == env["states"]["todo"].id


def test_a_state_that_cannot_be_created_is_a_warning(env):
    from django.db import IntegrityError

    original = engine._Run.ensure_state

    def flaky(self, status, *args):
        if status.name == "Homologação":
            raise IntegrityError("duplicate key value violates unique constraint")
        return original(self, status, *args)

    with_states(env)
    with patch.object(engine._Run, "ensure_state", flaky):
        result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert [s.name for s in new_states(env)] == ["Em revisão", "Bloqueado", "Weird"]
    assert any('Could not create the state of the status "Homologação"' in w for w in result.warnings)
