# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ClickUp plugin end to end: a fake ClickUp List imported through the framework's engine (``sync_link``)."""

from contextlib import contextmanager
from unittest.mock import patch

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
    PluginSyncRun,
    ProjectPluginLink,
    WorkspacePlugin,
)
from plane.license.utils.encryption import encrypt_data
from plane.plugins.importer.engine import get_plugin_bot, sync_link
from plane.plugins.registry import get_plugin
from plane.tests.automation_helpers import add_member, make_project, make_states, make_user, sync_pipeline

from .clickup_fake import HOUR, T0, TOKEN, FakeClickUp, offline, task

pytestmark = [pytest.mark.unit, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def _offline():
    with offline():
        yield


FILE_URL = "https://t900.p.clickup-attachments.com/t900/a1/spec.txt"


def fake_api():
    api = FakeClickUp(page_size=2)
    api.tasks["L1"] = [
        task(
            "t1",
            "Login page",
            T0,
            T0 + HOUR,
            custom_id="ENG-1",
            status="in progress",
            status_type="custom",
            priority={"priority": "urgent"},
            assignees=[
                {"id": 7, "username": "alice", "email": "alice@example.com"},
                {"id": 9, "username": "ghost", "email": "ghost@nowhere.com"},
            ],
            tags=[{"name": "bug"}, {"name": "frontend"}],
            markdown_description="Build the **login** page <script>alert(1)</script>",
            locations=[{"id": "SP1", "name": "Sprint 1"}],
            due_date=str(T0 + 5 * 24 * HOUR),
        ),
        task("t2", "Backend", T0 + HOUR, T0 + 2 * HOUR, status="to do"),
        task("t3", "Validate input", T0 + 2 * HOUR, T0 + 3 * HOUR, parent="t1", status="won't do", status_type="done"),
        task("t4", "Shipped", T0 + 3 * HOUR, T0 + 4 * HOUR, status="complete", status_type="closed"),
    ]
    api.comments["t1"] = [
        {
            "id": "c1",
            "comment": [{"text": "On it", "attributes": {"bold": True}}, {"text": "\n"}],
            "user": {"id": 7, "username": "alice", "email": "alice@example.com"},
            "date": str(T0 + 90 * 60 * 1000),
        },
        {
            "id": "c2",
            "comment_text": "<img src=x onerror=alert(1)>",
            "user": {"id": 9, "username": "Zed", "email": "zed@nowhere.com"},
            "date": str(T0 + 100 * 60 * 1000),
        },
    ]
    api.attachments["t1"] = [
        {"id": "a1", "title": "spec.txt", "mimetype": "text/plain", "size": 5, "url": FILE_URL},
    ]
    api.files[FILE_URL] = (200, b"hello")
    return api


@pytest.fixture
def env(workspace, create_user):
    InstancePlugin.objects.create(plugin_id="clickup", is_enabled=True)
    WorkspacePlugin.objects.create(
        workspace=workspace, plugin_id="clickup", is_enabled=True, settings={"api_token": encrypt_data(TOKEN)}
    )
    project = make_project(workspace, create_user, "CU")
    states = make_states(project)
    alice = make_user(workspace, email="alice@example.com")
    add_member(project, alice)
    link = ProjectPluginLink.objects.create(
        workspace=workspace,
        project=project,
        plugin_id="clickup",
        settings={
            "space_id": "S1",
            "list_id": "L1",
            "sprint_folder_id": "F1",
            "status_map": {"to do": str(states["backlog"].id)},
            "create_states": False,
        },
    )
    return {"workspace": workspace, "project": project, "states": states, "alice": alice, "link": link}


@contextmanager
def storage():
    with patch("plane.settings.storage.S3Storage.upload_file", return_value=True) as upload_file:
        yield upload_file


def run(link, api):
    with api.serve(), sync_pipeline(), storage():
        return sync_link(ProjectPluginLink.objects.select_related("project__workspace").get(pk=link.pk))


def issue_for(env, external_id):
    mapping = ExternalObjectMap.objects.get(
        project=env["project"], plugin_id="clickup", kind="work_item", external_id=external_id
    )
    return Issue.objects.get(pk=mapping.object_id)


def test_full_then_incremental_import(env):
    api = fake_api()
    result = run(env["link"], api)
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)
    assert result.created_count == 4 and not result.has_more

    one, two, three, four = (issue_for(env, i) for i in ("t1", "t2", "t3", "t4"))
    bot = get_plugin_bot(env["workspace"].id, get_plugin("clickup"))
    assert one.created_by_id == bot.id and one.name == "Login page"
    assert (one.external_source, one.external_id) == ("clickup", "t1")
    # description: Markdown converted, raw HTML escaped, footer with the ClickUp key
    assert "<strong>login</strong>" in one.description_html and "<script" not in one.description_html
    assert "ENG-1" in one.description_html and "Reporter: Carol" in one.description_html
    # statuses: by name ("In Progress"), by status_map, by type (done + "won't" → cancelled, closed → completed)
    assert one.state_id == env["states"]["progress"].id
    assert two.state_id == env["states"]["backlog"].id
    assert three.state_id == env["states"]["cancelled"].id
    assert four.state_id == env["states"]["done"].id
    assert one.priority == "urgent" and two.priority == "none"
    assert str(one.target_date) == "2026-01-06"
    assert set(Label.objects.filter(project=env["project"]).values_list("name", flat=True)) == {"bug", "frontend"}
    assert set(IssueAssignee.objects.filter(issue=one).values_list("assignee_id", flat=True)) == {env["alice"].id}
    assert any("ghost@nowhere.com" in w for w in result.warnings)
    # subtasks
    assert three.parent_id == one.id
    # sprint → cycle
    cycle = Cycle.objects.get(project=env["project"])
    assert cycle.external_id == "SP1" and cycle.name.startswith("Sprint 1")
    assert CycleIssue.objects.get(issue=one).cycle_id == cycle.id
    assert not CycleIssue.objects.filter(issue=two).exists()
    # comments: the member's own (safe HTML), the unknown author through the bot (escaped)
    comments = {c.external_id: c for c in IssueComment.objects.filter(issue=one)}
    assert comments["c1"].actor_id == env["alice"].id and comments["c1"].comment_html == "<p><strong>On it</strong></p>"
    assert comments["c2"].actor_id == bot.id and "<strong>Zed</strong> (via ClickUp)" in comments["c2"].comment_html
    assert "<img" not in comments["c2"].comment_html
    # attachments, downloaded without the token
    asset = FileAsset.objects.get(issue=one)
    assert asset.attributes["name"] == "spec.txt" and asset.size == 5
    download = next(r for r in api.requests if r[1] == FILE_URL)
    assert "Authorization" not in download[2]

    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.cursor["since"] == T0 + 4 * HOUR

    # incremental: only t2 changed (new status and comment); t1 isn't read again
    api.requests.clear()
    api.tasks["L1"][1].update(status={"status": "in progress", "type": "custom"}, date_updated=str(T0 + 6 * HOUR))
    api.comments["t2"] = [
        {"id": "c3", "comment_text": "moving", "user": {"email": "alice@example.com"}, "date": str(T0 + 6 * HOUR)}
    ]
    second = run(env["link"], api)
    assert second.status == PluginSyncRun.STATUS_SUCCESS, second.errors
    assert (second.created_count, second.updated_count) == (0, 1)
    assert issue_for(env, "t2").state_id == env["states"]["progress"].id
    assert IssueComment.objects.get(external_id="c3").actor_id == env["alice"].id
    task_requests = [url for _, url, _ in api.requests if "/list/L1/task" in url]
    assert task_requests and all(f"date_updated_gt={T0 + 4 * HOUR}" in url for url in task_requests)
    assert not any("/task/t1" in url for _, url, _ in api.requests)

    # a new comment alone (the task's fields unchanged) is imported too
    api.tasks["L1"][1]["date_updated"] = str(T0 + 7 * HOUR)
    api.comments["t2"].append(
        {
            "id": "c4",
            "comment_text": "done soon",
            "user": {"email": "x@y.z", "username": "X"},
            "date": str(T0 + 7 * HOUR),
        }
    )
    run(env["link"], api)
    assert IssueComment.objects.filter(issue=issue_for(env, "t2")).count() == 2

    # nothing changed: idempotent
    third = run(env["link"], api)
    assert (third.created_count, third.updated_count) == (0, 0)
    assert Issue.objects.filter(project=env["project"]).count() == 4
    assert IssueComment.objects.count() == 4 and FileAsset.objects.count() == 1 and Cycle.objects.count() == 1


def test_auth_failure_marks_the_link(env):
    api = fake_api()
    api.token = "pk_rotated"
    result = run(env["link"], api)
    assert result.status == PluginSyncRun.STATUS_ERROR
    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    assert link.status == ProjectPluginLink.STATUS_ERROR and "Check the credentials" in link.last_error
    assert TOKEN not in link.last_error
    assert Issue.objects.filter(project=env["project"]).count() == 0


def test_tasks_removed_from_the_list_are_archived_when_enabled(env):
    api = fake_api()
    run(env["link"], api)
    removed = api.tasks["L1"].pop(1)
    run(env["link"], api)
    assert issue_for(env, removed["id"]).archived_at is None

    link = ProjectPluginLink.objects.get(pk=env["link"].pk)
    link.settings = {**link.settings, "archive_deleted": True}
    link.save()
    result = run(env["link"], api)
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert issue_for(env, removed["id"]).archived_at is not None
    assert all(issue_for(env, i).archived_at is None for i in ("t1", "t3", "t4"))


def test_a_failing_comment_fetch_only_fails_that_task(env):
    api = fake_api()
    api.fail["/task/t2/comment"] = 500
    result = run(env["link"], api)
    assert result.status == PluginSyncRun.STATUS_PARTIAL
    assert [e["external_id"] for e in result.errors] == ["t2"]
    assert Issue.objects.filter(project=env["project"]).count() == 3


def test_a_failed_task_is_retried_on_the_next_run(env):
    api = fake_api()
    api.comments["t2"] = [
        {"id": "c9", "comment_text": "later", "user": {"username": "alice", "email": "alice@example.com"}, "date": "1"}
    ]
    api.fail["/task/t2/comment"] = 500
    run(env["link"], api)
    assert ProjectPluginLink.objects.get(pk=env["link"].pk).cursor["_retry"] == {"t2": 1}

    # ClickUp recovered; t2 did not change, so only the retry reads it (GET /task/t2)
    del api.fail["/task/t2/comment"]
    api.requests.clear()
    result = run(env["link"], api)
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert result.created_count == 1
    assert "/task/t2" in api.paths() and "/task/t2/comment" in api.paths()
    two = issue_for(env, "t2")
    assert two.name == "Backend"
    assert IssueComment.objects.filter(issue=two).count() == 1
    assert "_retry" not in ProjectPluginLink.objects.get(pk=env["link"].pk).cursor
