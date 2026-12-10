# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The Jira plugin's manifest and hooks: connection test, board options and project link validation."""

import pytest

from plane.plugins.base import KIND_SECRET, PluginAuthError, PluginContext, PluginValidationError
from plane.plugins.registry import check_plugin, get_plugin

from .fake import EMAIL, SITE, TOKEN, FakeJira

pytestmark = pytest.mark.unit

SETTINGS = {"site_url": SITE, "email": EMAIL, "api_token": TOKEN}


@pytest.fixture
def jira():
    fake = FakeJira()
    with fake.patched():
        yield fake


def context(workspace_settings=None, **project_settings):
    plugin = get_plugin("jira")
    return PluginContext(
        plugin=plugin,
        workspace=None,
        workspace_settings=workspace_settings or dict(SETTINGS),
        project_settings=project_settings,
    )


def test_manifest():
    plugin = get_plugin("jira")
    assert plugin is not None and plugin.is_importer and not plugin.hidden
    check_plugin(plugin, "jira")
    manifest = plugin.manifest()
    assert manifest["icon"] == "jira"
    workspace = {f["key"]: f for f in manifest["workspace_settings_schema"]}
    assert set(workspace) == {"site_url", "email", "api_token"}
    assert workspace["api_token"]["kind"] == KIND_SECRET
    assert "id.atlassian.com/manage-profile/security/api-tokens" in workspace["api_token"]["hint"]
    project = [f["key"] for f in manifest["project_settings_schema"]]
    assert project[:2] == ["board_id", "jql_filter"]
    assert {"status_map", "epic_mode", "archive_deleted", "sync_interval_minutes"} <= set(project)


def test_connection_test(jira):
    plugin = get_plugin("jira")
    assert plugin.validate_workspace_settings(context()) == "Connected as Jira Bot."
    assert jira.calls[-1] == ("GET", f"{SITE}/rest/api/3/myself")


def test_connection_test_with_a_bad_token(jira):
    with pytest.raises(PluginAuthError) as error:
        get_plugin("jira").validate_workspace_settings(context({**SETTINGS, "api_token": "nope"}))
    assert error.value.message == "Jira rejected the email or the API token."
    assert TOKEN not in error.value.message


def test_connection_test_rejects_http(jira):
    with pytest.raises(PluginValidationError) as error:
        get_plugin("jira").validate_workspace_settings(context({**SETTINGS, "site_url": "http://acme.atlassian.net"}))
    assert error.value.field == "site_url"
    assert jira.calls == []


def test_board_options(jira):
    plugin = get_plugin("jira")
    options = plugin.list_options("boards", context())
    assert [(o.value, o.label, o.description) for o in options] == [
        ("1", "Web (WEB)", "Scrum · Website"),
        ("2", "Ops (OPS)", "Kanban · Ops"),
    ]
    assert [o.value for o in plugin.list_options("boards", context(), query="op")] == ["2"]
    assert "name=op" in jira.calls[-1][1]
    with pytest.raises(PluginValidationError):
        plugin.list_options("projects", context())


def test_board_options_are_paginated(jira):
    jira.boards = [{"id": n, "name": f"Board {n}", "type": "kanban"} for n in range(1, 121)]
    options = get_plugin("jira").list_options("boards", context())
    assert len(options) == 120 and options[0].label == "Board 1"
    assert sum(1 for _, url in jira.calls if "/rest/agile/1.0/board?" in url) == 3


def test_project_link_validation(jira):
    plugin = get_plugin("jira")
    plugin.validate_project_settings(context(board_id="1", jql_filter="labels = plane"))
    with pytest.raises(PluginValidationError) as error:
        plugin.validate_project_settings(context(board_id=""))
    assert error.value.field == "board_id"
    with pytest.raises(PluginValidationError) as error:
        plugin.validate_project_settings(context(board_id="99"))
    assert error.value.field == "board_id"
    with pytest.raises(PluginValidationError) as error:
        plugin.validate_project_settings(context(board_id="1", jql_filter="bad jql"))
    assert error.value.field == "jql_filter"
