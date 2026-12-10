# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""HTTP access to a Jira site: the site URL, Basic auth (``email:api_token``) and redirects that never carry the
credentials to another host."""

# Python imports
import re
from urllib.parse import urljoin, urlparse

# Django imports
from django.conf import settings

# Third party imports
import requests

# Module imports
from plane.plugins.base import PluginValidationError
from plane.plugins.http import PluginHTTPClient, basic_auth_header
from plane.utils.url_security import pinned_fetch

REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 5
# Headers that are dropped when a redirect leaves the site (e.g. an attachment stored on Atlassian's media host)
CREDENTIAL_HEADERS = ("authorization", "cookie", "proxy-authorization")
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


def _origin(url):
    parsed = urlparse(url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return (parsed.scheme.lower(), (parsed.hostname or "").lower(), port)


class JiraHTTPClient(PluginHTTPClient):
    """:class:`PluginHTTPClient` that follows redirects itself: every hop is still validated and pinned (SSRF), and
    the ``Authorization`` header is only sent to the site's own origin (Jira redirects attachment downloads to a
    media host, which gets a signed URL and must not get the API token)."""

    def _send(self, method, url, headers, **kwargs):
        origin = _origin(url)
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            hop_headers = headers
            if _origin(current) != origin:
                hop_headers = {k: v for k, v in headers.items() if k.lower() not in CREDENTIAL_HEADERS}
            response = pinned_fetch(
                method,
                current,
                allowed_ips=settings.WEBHOOK_ALLOWED_IPS,
                allowed_hosts=settings.WEBHOOK_ALLOWED_HOSTS,
                headers=hop_headers,
                timeout=self.timeout,
                **kwargs,
            )
            location = response.headers.get("Location") if response.status_code in REDIRECT_STATUSES else None
            if not location:
                return response
            response.close()
            current = urljoin(current, location)
            if response.status_code == 303 and method != "HEAD":
                method = "GET"
                kwargs.pop("data", None)
        raise requests.TooManyRedirects(f"More than {MAX_REDIRECTS} redirects.")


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
