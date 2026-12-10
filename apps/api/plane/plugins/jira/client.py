# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""HTTP access to a Jira site: the site URL and Basic auth (``email:api_token``). Redirects are followed by the core
client, which never carries the credentials to another origin (Jira redirects attachment downloads to a media host)."""

# Python imports
import re
from urllib.parse import urlparse

# Module imports
from plane.plugins.base import PluginValidationError
from plane.plugins.http import PluginHTTPClient, basic_auth_header

# Path segments of Jira web pages, cut from a pasted self-hosted URL ("https://example.com/jira/browse/WEB-1" →
# "https://example.com/jira"); Jira Cloud sites keep only their origin
UI_PATH_RE = re.compile(r"/(browse|secure|projects|rest|plugins|issues|servicedesk)(/|$).*", re.IGNORECASE)
CLOUD_SUFFIXES = (".atlassian.net", ".jira.com")


def normalize_site_url(raw):
    """``https://host[/context]`` of a Jira site. Raises :class:`PluginValidationError` (field ``site_url``)."""
    value = str(raw or "").strip()
    if not value:
        raise PluginValidationError("The Jira site URL is required.", field="site_url")
    if "://" not in value:
        value = f"https://{value}"
    parsed = urlparse(value)
    if parsed.scheme.lower() != "https":
        raise PluginValidationError("The Jira site URL must use https.", field="site_url")
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password:
        raise PluginValidationError("The Jira site URL is not valid.", field="site_url")
    netloc = host if parsed.port in (None, 443) else f"{host}:{parsed.port}"
    if host.endswith(CLOUD_SUFFIXES):
        return f"https://{netloc}"
    # self-hosted Jira may live under a context path (https://example.com/jira)
    path = UI_PATH_RE.sub("", parsed.path or "").rstrip("/")
    return f"https://{netloc}{path}"


class JiraHTTPClient(PluginHTTPClient):
    """The Jira site's client. The core client follows redirects hop by hop (each one validated and pinned) and only
    sends the ``Authorization`` header to the site's own origin (an attachment download is redirected to a media host,
    which gets a signed URL and must not get the API token)."""


def jira_client(workspace_settings, **kwargs):
    """The client of a workspace's Jira site (``site_url``, ``email``, ``api_token``)."""
    site = normalize_site_url(workspace_settings.get("site_url"))
    email = str(workspace_settings.get("email") or "").strip()
    token = str(workspace_settings.get("api_token") or "").strip()
    if not email:
        raise PluginValidationError("The email is required.", field="email")
    if not token:
        raise PluginValidationError("The API token is required.", field="api_token")
    return JiraHTTPClient(site, headers={"Authorization": basic_auth_header(email, token)}, **kwargs)
