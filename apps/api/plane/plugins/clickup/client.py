# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The ClickUp API v2 client (no SDK): ``Authorization: <personal token>`` on ``https://api.clickup.com/api/v2``.

Rate limits: ClickUp allows ~100 requests per minute per token and answers 429 with ``X-RateLimit-Reset`` (epoch
seconds) but usually no ``Retry-After``. :class:`ClickUpClient` turns that header into a ``Retry-After`` for the core
client's retry loop, and when a response says no requests are left (``X-RateLimit-Remaining: 0``) it waits for the
reset before the next request (both capped at 60 s).
"""

# Python imports
import math
import time
from urllib.parse import urlparse

# Module imports
from plane.plugins.base import PluginAuthError, PluginError, PluginValidationError
from plane.plugins.http import MAX_RETRY_AFTER_SECONDS, PluginHTTPClient

API_URL = "https://api.clickup.com/api/v2"
PAGE_SIZE = 100  # ClickUp's fixed page size of "Get Tasks"
COMMENT_PAGE_SIZE = 25  # ClickUp returns the 25 newest comments per call
ATTACHMENT_HOST_SUFFIXES = ("clickup.com", "clickup-attachments.com")


def _header(response, name):
    headers = getattr(response, "headers", None) or {}
    value = headers.get(name)
    if value is None:
        value = headers.get(name.lower())
    return value


class ClickUpClient(PluginHTTPClient):
    """``ClickUpClient(token)``. ``clock`` / ``sleep`` are injectable for tests."""

    def __init__(self, token, clock=None, **kwargs):
        super().__init__(API_URL, headers={"Authorization": str(token or "").strip()}, **kwargs)
        self.clock = clock or time.time
        self._wait_until = None

    # ------------------------------------------------------------------------------------------------------
    # Rate limit
    # ------------------------------------------------------------------------------------------------------

    def _reset_wait(self, response):
        """Seconds until ``X-RateLimit-Reset`` (None when absent/invalid), capped."""
        reset = _header(response, "X-RateLimit-Reset")
        if reset is None:
            return None
        try:
            seconds = float(reset) - self.clock()
        except (TypeError, ValueError):
            return None
        return min(max(seconds, 0.0), float(MAX_RETRY_AFTER_SECONDS))

    def _send(self, method, url, headers, **kwargs):
        if self._wait_until is not None:
            remaining = self._wait_until - self.clock()
            self._wait_until = None
            if remaining > 0:
                self.sleep(min(remaining, MAX_RETRY_AFTER_SECONDS))
        response = super()._send(method, url, headers, **kwargs)
        wait = self._reset_wait(response)
        if wait is not None:
            if response.status_code == 429 and not _header(response, "Retry-After"):
                # the core client waits Retry-After (else a short backoff that ClickUp's window outlasts)
                response.headers["Retry-After"] = str(max(int(math.ceil(wait)), 1))
            elif response.status_code < 400 and str(_header(response, "X-RateLimit-Remaining")) == "0":
                self._wait_until = self.clock() + wait
        return response

    # ------------------------------------------------------------------------------------------------------
    # Endpoints
    # ------------------------------------------------------------------------------------------------------

    def me(self):
        return (self.get_json("/user") or {}).get("user") or {}

    def teams(self):
        """The ClickUp Workspaces ("teams" in API v2) the token can see."""
        return (self.get_json("/team") or {}).get("teams") or []

    def spaces(self, team_id):
        return (self.get_json(f"/team/{team_id}/space", params={"archived": "false"}) or {}).get("spaces") or []

    def folders(self, space_id):
        return (self.get_json(f"/space/{space_id}/folder", params={"archived": "false"}) or {}).get("folders") or []

    def folderless_lists(self, space_id):
        return (self.get_json(f"/space/{space_id}/list", params={"archived": "false"}) or {}).get("lists") or []

    def folder(self, folder_id):
        return self.get_json(f"/folder/{folder_id}") or {}

    def get_list(self, list_id):
        return self.get_json(f"/list/{list_id}") or {}

    def tasks(self, list_id, page, include_closed=True, updated_after=None, markdown=True):
        """One page of a List's tasks (subtasks and tasks of other Lists added to it included) and whether it is the
        last one. Ordered by creation date, so pages don't shift when tasks are updated during an import."""
        params = {
            "page": page,
            "subtasks": "true",
            "include_closed": "true" if include_closed else "false",
            "include_timl": "true",
            "order_by": "created",
        }
        if markdown:
            params["include_markdown_description"] = "true"
        if updated_after is not None:
            params["date_updated_gt"] = int(updated_after)
        data = self.get_json(f"/list/{list_id}/task", params=params) or {}
        return data.get("tasks") or [], bool(data.get("last_page")) or len(data.get("tasks") or []) < PAGE_SIZE

    def task(self, task_id):
        return self.get_json(f"/task/{task_id}") or {}

    def task_detail(self, task_id):
        """One task with its Markdown description (no subtasks), like a row of :meth:`tasks`; None when it doesn't
        exist (404)."""
        try:
            return self.get_json(
                f"/task/{task_id}",
                params={"include_markdown_description": "true", "include_subtasks": "false"},
            ) or None
        except PluginAuthError:
            raise
        except PluginError as e:
            if e.code == "http_404":
                return None
            raise

    def comments(self, task_id, start=None, start_id=None):
        params = {"start": start, "start_id": start_id} if start and start_id else None
        return (self.get_json(f"/task/{task_id}/comment", params=params) or {}).get("comments") or []

    def replies(self, comment_id):
        return (self.get_json(f"/comment/{comment_id}/reply") or {}).get("comments") or []

    def download_attachment(self, url, max_bytes):
        """An attachment's bytes. ClickUp attachment URLs are usually public (the token must not go to S3); when the
        host answers 401/403 and is ClickUp's, retry with the token. Never raises :class:`PluginAuthError` (a file
        that can't be read must not stop the import)."""
        files = PluginHTTPClient(timeout=self.timeout, max_retries=self.max_retries, sleep=self.sleep)
        try:
            return files.download(url, max_bytes)
        except PluginAuthError:
            host = (urlparse(url).hostname or "").lower()
            if not any(host == suffix or host.endswith(f".{suffix}") for suffix in ATTACHMENT_HOST_SUFFIXES):
                raise PluginError("The file host refused the download.")
        try:
            return self.download(url, max_bytes)
        except PluginAuthError:
            raise PluginError("ClickUp refused the download.")


def resolve_team_id(client, workspace_settings):
    """The configured ClickUp Workspace, or the only one the token can see."""
    team_id = str(workspace_settings.get("team_id") or "").strip()
    if team_id:
        return team_id
    teams = client.teams()
    if len(teams) == 1:
        return str(teams[0].get("id"))
    if not teams:
        raise PluginValidationError("The token can't see any ClickUp Workspace.", field="api_token")
    raise PluginValidationError(
        "The token can see several ClickUp Workspaces: pick one in the workspace integration settings.",
        field="team_id",
    )
