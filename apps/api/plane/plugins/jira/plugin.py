# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The Jira plugin's manifest.

Workspace settings (one Jira account per workspace): ``site_url`` (``https://<site>.atlassian.net``; another https
host is accepted, e.g. a custom domain; a host on a private network must be allowed with ``WEBHOOK_ALLOWED_HOSTS``),
``email`` and ``api_token`` (Basic auth). Project link: ``board_id`` (a Jira board; its backlog and sprints) and an
optional ``jql_filter`` ANDed with the board's filter, ``import_development`` (pull requests, branches and commits
from Jira's development panel, default on) and ``create_members`` (people with a visible email become members; only a
workspace admin can turn it on). See :mod:`plane.plugins.jira.importer`.
"""

# Module imports
from plane.plugins.base import (
    CAPABILITY_IMPORTER,
    KIND_EMAIL,
    KIND_SECRET,
    KIND_SELECT,
    KIND_TEXT,
    KIND_URL,
    Option,
    Plugin,
    PluginAuthError,
    PluginError,
    PluginValidationError,
    SettingField,
)

from plane.plugins.importer import create_members_field, import_development_field

from .client import jira_client
from .importer import JiraImporter, clean_jql

API_TOKEN_URL = "https://id.atlassian.com/manage-profile/security/api-tokens"
BOARD_PAGE_SIZE = 50
MAX_BOARD_PAGES = 4


def board_option(board):
    location = board.get("location") or {}
    name = str(board.get("name") or board.get("id"))
    project_key = location.get("projectKey")
    label = f"{name} ({project_key})" if project_key else name
    details = [str(board.get("type") or "").capitalize(), str(location.get("displayName") or "")]
    return Option(value=str(board["id"]), label=label, description=" · ".join(d for d in details if d))


class JiraPlugin(Plugin):
    id = "jira"
    name = "Jira"
    description = "Continuously import the issues of a Jira board: statuses, people, comments, sprints and epics."
    version = "1.0.0"
    icon = "jira"
    capabilities = (CAPABILITY_IMPORTER,)
    importer_class = JiraImporter
    external_name = "issue"
    imports = (
        "Issues (title, description, priority, labels, start and due dates)",
        "Statuses, mapped to project states",
        "Assignees and reporters, matched by email (optionally added as members)",
        "Comments",
        "Attachments, and images inside descriptions and comments",
        "Pull requests, branches and commits (Development panel)",
        "Sub-tasks as sub-work items",
        "Sprints as cycles",
        "Epics as parent work items or modules",
    )

    workspace_settings_schema = [
        SettingField(
            key="site_url",
            kind=KIND_URL,
            label="Jira site URL",
            required=True,
            placeholder="https://your-company.atlassian.net",
            hint="Your Jira Cloud address. A Jira on a private network must be allowed by the instance admin "
            "(WEBHOOK_ALLOWED_HOSTS).",
        ),
        SettingField(
            key="email",
            kind=KIND_EMAIL,
            label="Atlassian account email",
            required=True,
            placeholder="you@company.com",
            hint="The account that owns the API token. Only what this account can see in Jira is imported.",
        ),
        SettingField(
            key="api_token",
            kind=KIND_SECRET,
            label="API token",
            required=True,
            hint=f"Create one at {API_TOKEN_URL}.",
        ),
    ]
    project_settings_schema = [
        SettingField(
            key="board_id",
            kind=KIND_SELECT,
            label="Jira board",
            required=True,
            options_source="boards",
            hint="Every issue of the board is imported: backlog, sprints and the epics they belong to.",
        ),
        SettingField(
            key="jql_filter",
            kind=KIND_TEXT,
            label="Extra JQL filter",
            placeholder='issuetype != Bug AND labels = "plane"',
            hint="Optional. Only the board's issues that also match this JQL are imported.",
        ),
        import_development_field(),
        create_members_field(),
    ]

    def validate_workspace_settings(self, context):
        client = jira_client(context.workspace_settings)
        try:
            me = client.get_json("/rest/api/3/myself")
        except PluginAuthError as e:
            raise PluginAuthError("Jira rejected the email or the API token.", code=e.code)
        except PluginError as e:
            if e.code == "http_404":
                raise PluginValidationError("This address is not a Jira Cloud site.", field="site_url")
            raise
        return f"Connected as {(me or {}).get('displayName') or (me or {}).get('emailAddress') or 'Jira user'}."

    def validate_project_settings(self, context):
        board_id = str(context.project_settings.get("board_id") or "").strip()
        if not board_id.isdigit():
            raise PluginValidationError("Pick a Jira board.", field="board_id")
        client = jira_client(context.workspace_settings)
        try:
            client.get_json(f"/rest/agile/1.0/board/{board_id}")
        except PluginError as e:
            if e.code == "http_404":
                raise PluginValidationError("This board doesn't exist or the account can't see it.", field="board_id")
            raise
        jql = clean_jql(context.project_settings.get("jql_filter"))
        if jql:
            try:
                client.get_json(
                    f"/rest/software/1.0/board/{board_id}/issue",
                    params={"jql": jql, "fields": "updated", "maxResults": 1, "validateQuery": "true"},
                )
            except PluginError as e:
                if e.code == "http_400":
                    raise PluginValidationError("Jira rejected the JQL filter.", field="jql_filter")
                raise

    def list_options(self, source, context, query="", params=None):
        if source != "boards":
            return super().list_options(source, context, query, params)
        client = jira_client(context.workspace_settings)
        options = []
        start = 0
        for _ in range(MAX_BOARD_PAGES):
            request = {"startAt": start, "maxResults": BOARD_PAGE_SIZE}
            if query and query.strip():
                request["name"] = query.strip()
            page = client.get_json("/rest/agile/1.0/board", params=request) or {}
            boards = [b for b in page.get("values") or [] if isinstance(b, dict) and b.get("id") is not None]
            options += [board_option(b) for b in boards]
            start += len(boards)
            if not boards or page.get("isLast", True):
                break
        return options
