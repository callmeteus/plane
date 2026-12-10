# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Jira → Plane mapping helpers, the site URL and the client's redirect handling."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from plane.plugins.base import PluginValidationError
from plane.plugins.jira.client import JiraHTTPClient, jira_client, normalize_site_url
from plane.plugins.jira.importer import (
    clean_jql,
    discover_fields,
    is_epic_type,
    map_priority,
    map_status_category,
    parse_datetime,
    pick_sprint,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://acme.atlassian.net", "https://acme.atlassian.net"),
        ("acme.atlassian.net", "https://acme.atlassian.net"),
        ("https://ACME.atlassian.net/jira/software/projects/WEB/boards/1", "https://acme.atlassian.net"),
        ("https://acme.atlassian.net/browse/WEB-1?focused=1", "https://acme.atlassian.net"),
        ("https://jira.example.com/", "https://jira.example.com"),
        ("https://example.com/jira/browse/WEB-1", "https://example.com/jira"),
        ("https://example.com:8443/tools/jira", "https://example.com:8443/tools/jira"),
    ],
)
def test_site_url_is_normalized(raw, expected):
    assert normalize_site_url(raw) == expected


@pytest.mark.parametrize("raw", ["", "http://acme.atlassian.net", "https://user:pw@acme.atlassian.net", "https://"])
def test_bad_site_urls(raw):
    with pytest.raises(PluginValidationError) as error:
        normalize_site_url(raw)
    assert error.value.field == "site_url"


def test_client_uses_basic_auth():
    client = jira_client({"site_url": "https://acme.atlassian.net", "email": "a@b.com", "api_token": "t"})
    assert client.base_url == "https://acme.atlassian.net"
    assert client.headers["Authorization"] == "Basic YUBiLmNvbTp0"
    with pytest.raises(PluginValidationError):
        jira_client({"site_url": "https://acme.atlassian.net", "email": "a@b.com", "api_token": ""})


def _hop(status, location=None):
    response = MagicMock(status_code=status, headers={"Location": location} if location else {})
    return response


def test_redirects_keep_the_credentials_on_the_site_only():
    client = JiraHTTPClient("https://acme.atlassian.net", headers={"Authorization": "Basic x"})
    hops = [
        _hop(303, "/rest/api/3/attachment/content/1/redirected"),
        _hop(302, "https://api.media.atlassian.com/file/1/binary?token=signed"),
        _hop(200),
    ]
    with patch("plane.plugins.jira.client.pinned_fetch", side_effect=hops) as fetch:
        response = client._send(
            "GET", "https://acme.atlassian.net/rest/api/3/attachment/content/1", dict(client.headers)
        )
    assert response.status_code == 200
    urls = [call.args[1] for call in fetch.call_args_list]
    assert urls == [
        "https://acme.atlassian.net/rest/api/3/attachment/content/1",
        "https://acme.atlassian.net/rest/api/3/attachment/content/1/redirected",
        "https://api.media.atlassian.com/file/1/binary?token=signed",
    ]
    auth = [call.kwargs["headers"].get("Authorization") for call in fetch.call_args_list]
    assert auth == ["Basic x", "Basic x", None]
    assert all(hop.close.called for hop in hops[:2])


def test_redirect_loops_stop():
    import requests

    client = JiraHTTPClient("https://acme.atlassian.net", headers={"Authorization": "Basic x"}, max_retries=0)
    with patch("plane.plugins.jira.client.pinned_fetch", side_effect=lambda *a, **k: _hop(302, "/loop")):
        with pytest.raises(requests.TooManyRedirects):
            client._send("GET", "https://acme.atlassian.net/x", dict(client.headers))


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Highest", "urgent"),
        ("blocker", "urgent"),
        ("High", "high"),
        ("CRITICAL", "high"),
        ("Medium", "medium"),
        ("Major", "medium"),
        ("Low", "low"),
        ("Lowest", "low"),
        ("Trivial", "low"),
        ("Minor", "low"),
        ("P1 - whatever", "none"),
    ],
)
def test_priority_map(name, expected):
    assert map_priority({"name": name}) == expected


def test_priority_missing():
    assert map_priority(None) == "none"


@pytest.mark.parametrize(
    "name,key,expected",
    [
        ("To Do", "new", "unstarted"),
        ("Product Backlog", "new", "backlog"),
        ("In Progress", "indeterminate", "started"),
        ("Done", "done", "completed"),
        ("Won't Do", "done", "cancelled"),
        ("Cancelled", "done", "cancelled"),
        ("Odd", "undefined", ""),
    ],
)
def test_status_category(name, key, expected):
    assert map_status_category({"name": name, "statusCategory": {"key": key}}) == expected


def test_epic_type():
    assert is_epic_type({"name": "Épico", "hierarchyLevel": 1})
    assert is_epic_type({"name": "Epic"})
    assert not is_epic_type({"name": "Story", "hierarchyLevel": 0})


def test_parse_datetime():
    assert parse_datetime("2026-01-02T10:30:00.000-0300") == datetime(2026, 1, 2, 13, 30, tzinfo=timezone.utc)
    assert parse_datetime("2026-01-02T10:30:00Z") == datetime(2026, 1, 2, 10, 30, tzinfo=timezone.utc)
    assert parse_datetime("nope") is None and parse_datetime(None) is None


def test_pick_sprint_prefers_the_open_sprint():
    sprints = [
        {"id": 1, "name": "S1", "state": "closed", "boardId": 1, "completeDate": "2026-01-10T00:00:00.000Z"},
        {"id": 3, "name": "S3", "state": "future", "boardId": 1},
        {"id": 2, "name": "S2", "state": "active", "boardId": 1, "startDate": "2026-01-11T00:00:00.000Z"},
    ]
    sprint = pick_sprint(sprints, "1")
    assert (sprint.external_id, sprint.name, sprint.state) == ("2", "S2", "active")
    assert sprint.start_date == datetime(2026, 1, 11, tzinfo=timezone.utc)
    assert pick_sprint(sprints[:2], "1").external_id == "3"


def test_pick_sprint_closed_prefers_this_board_then_the_latest():
    sprints = [
        {"id": 1, "name": "S1", "state": "closed", "boardId": 1, "completeDate": "2026-01-10T00:00:00.000Z"},
        {"id": 4, "name": "S4", "state": "closed", "boardId": 1, "completeDate": "2026-02-10T00:00:00.000Z"},
        {"id": 9, "name": "Other", "state": "closed", "boardId": 7, "completeDate": "2026-03-10T00:00:00.000Z"},
    ]
    assert pick_sprint(sprints, "1").external_id == "4"
    assert pick_sprint(None) is None and pick_sprint([]) is None


def test_pick_sprint_legacy_string():
    legacy = [
        "com.atlassian.greenhopper.service.sprint.Sprint@1a2b[id=12,rapidViewId=1,state=ACTIVE,name=Sprint, the 12th,"
        "startDate=2026-01-01T10:00:00.000Z,endDate=2026-01-14T10:00:00.000Z,completeDate=<null>,sequence=12,goal=]"
    ]
    sprint = pick_sprint(legacy, "1")
    assert (sprint.external_id, sprint.name, sprint.state) == ("12", "Sprint, the 12th", "active")
    assert sprint.end_date == datetime(2026, 1, 14, 10, tzinfo=timezone.utc)


def test_discover_fields_by_schema_and_name():
    rows = [
        {"id": "customfield_1", "name": "Sprint", "schema": {"custom": "com.pyxis.greenhopper.jira:gh-sprint"}},
        {"id": "customfield_2", "name": "Epic Link", "schema": {"custom": "com.pyxis.greenhopper.jira:gh-epic-link"}},
        {"id": "customfield_3", "name": "Story Points", "schema": {"type": "number"}},
        {"id": "customfield_4", "name": "Story point estimate", "schema": {"type": "number"}},
        {"id": "customfield_5", "name": "Start date", "schema": {"type": "date"}},
        {"id": "customfield_6", "name": "Story Points", "schema": {"type": "string"}},
    ]
    found = discover_fields(rows, estimation_field="customfield_4")
    assert found == {
        "sprint": "customfield_1",
        "epic_link": "customfield_2",
        "story_points": ["customfield_4", "customfield_3"],
        "start_date": "customfield_5",
    }
    # a time estimate is not story points; names are the fallback when the schema is unknown
    renamed = [{"id": "customfield_9", "name": "Sprint", "schema": {"type": "array"}}]
    assert discover_fields(renamed, estimation_field="timeoriginalestimate") == {
        "sprint": "customfield_9",
        "epic_link": None,
        "story_points": [],
        "start_date": None,
    }


def test_clean_jql_drops_order_by():
    assert clean_jql("project = WEB ORDER BY Rank ASC") == "project = WEB"
    assert clean_jql("  labels = x  ") == "labels = x"
    assert clean_jql(None) == ""
