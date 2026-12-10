# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""HTTP client for plugins: SSRF-safe requests with retries, backoff and ``Retry-After``.

Every request goes through ``plane.utils.url_security`` (the host is resolved, validated and pinned, so a workspace
admin can't point a plugin at internal addresses). A self-hosted service on a private network must be allowed with
``WEBHOOK_ALLOWED_HOSTS`` / ``WEBHOOK_ALLOWED_IPS``, like outgoing webhooks.

- 429 and 502/503/504: retried up to ``max_retries`` times, waiting ``Retry-After`` (capped) or an exponential
  backoff; still failing → :class:`PluginRateLimitError` (429) / :class:`PluginError`.
- 401 / 403 → :class:`PluginAuthError` (the link shows "check the credentials").
- other 4xx/5xx → :class:`PluginError` with the status code.
"""

# Python imports
import base64
import json
import time
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

# Django imports
from django.conf import settings
from django.utils import timezone

# Third party imports
import requests

# Module imports
from plane.plugins.base import PluginAuthError, PluginError, PluginRateLimitError
from plane.utils.url_security import pinned_fetch_following_redirects

RETRY_STATUSES = {429, 502, 503, 504}
MAX_RETRY_AFTER_SECONDS = 60
DEFAULT_TIMEOUT = 30
USER_AGENT = "Plane-Plugin"


def basic_auth_header(username, password):
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {token}"


def _retry_after_seconds(response, attempt, backoff):
    value = response.headers.get("Retry-After") if response is not None else None
    if value:
        try:
            return min(max(float(value), 0), MAX_RETRY_AFTER_SECONDS)
        except ValueError:
            try:
                delta = (parsedate_to_datetime(value) - timezone.now()).total_seconds()
                return min(max(delta, 0), MAX_RETRY_AFTER_SECONDS)
            except (TypeError, ValueError):
                pass
    return min(backoff * (2**attempt), MAX_RETRY_AFTER_SECONDS)


class PluginHTTPClient:
    """``client.get_json("/rest/api/3/search", params={...})``.

    ``base_url``: prefix of relative paths. ``headers``: sent with every request (e.g. ``Authorization``).
    ``sleep``: injectable for tests.
    """

    def __init__(self, base_url="", headers=None, timeout=DEFAULT_TIMEOUT, max_retries=4, backoff=1.0, sleep=None):
        self.base_url = (base_url or "").rstrip("/")
        self.headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep or time.sleep

    def url(self, path, params=None):
        url = path if path.startswith(("http://", "https://")) else f"{self.base_url}/{path.lstrip('/')}"
        if params:
            query = urlencode({k: v for k, v in params.items() if v is not None}, doseq=True)
            url = f"{url}{'&' if '?' in url else '?'}{query}"
        return url

    def _send(self, method, url, headers, **kwargs):
        response, _ = pinned_fetch_following_redirects(
            method,
            url,
            allowed_ips=settings.WEBHOOK_ALLOWED_IPS,
            allowed_hosts=settings.WEBHOOK_ALLOWED_HOSTS,
            headers=headers,
            timeout=self.timeout,
            **kwargs,
        )
        return response

    def request(self, method, path, params=None, json_body=None, headers=None, stream=False):
        """The response of a successful (2xx/3xx) request. See the module docstring for errors."""
        url = self.url(path, params)
        request_headers = {**self.headers, **(headers or {})}
        kwargs = {}
        if json_body is not None:
            kwargs["data"] = json.dumps(json_body)
            request_headers.setdefault("Content-Type", "application/json")
        if stream:
            kwargs["stream"] = True
        attempt = 0
        while True:
            try:
                response = self._send(method, url, request_headers, **kwargs)
            except ValueError as e:
                raise PluginError(f"The address is not allowed: {e}")
            except requests.RequestException as e:
                if attempt >= self.max_retries:
                    raise PluginError(f"Could not reach the service ({type(e).__name__}).")
                self.sleep(min(self.backoff * (2**attempt), MAX_RETRY_AFTER_SECONDS))
                attempt += 1
                continue
            status_code = response.status_code
            if status_code in RETRY_STATUSES and attempt < self.max_retries:
                wait = _retry_after_seconds(response, attempt, self.backoff)
                response.close()
                self.sleep(wait)
                attempt += 1
                continue
            if status_code < 400:
                return response
            response.close()
            if status_code in (401, 403):
                raise PluginAuthError(
                    f"The service rejected the credentials (HTTP {status_code}).", code=f"http_{status_code}"
                )
            if status_code == 429:
                raise PluginRateLimitError("The service is rate limiting requests (HTTP 429).", code="http_429")
            raise PluginError(f"The service answered HTTP {status_code}.", code=f"http_{status_code}")

    def get_json(self, path, params=None, headers=None):
        response = self.request("GET", path, params=params, headers=headers)
        try:
            return response.json()
        except ValueError:
            raise PluginError("The service sent an invalid response.")
        finally:
            response.close()

    def post_json(self, path, json_body=None, params=None, headers=None):
        response = self.request("POST", path, params=params, json_body=json_body, headers=headers)
        try:
            return response.json() if response.content else {}
        except ValueError:
            raise PluginError("The service sent an invalid response.")
        finally:
            response.close()

    def download(self, url, max_bytes, headers=None):
        """The body of ``url`` as bytes; :class:`PluginError` when it is larger than ``max_bytes``."""
        response = self.request("GET", url, headers=headers, stream=True)
        try:
            chunks = []
            total = 0
            for chunk in response.iter_content(chunk_size=64 * 1024):
                total += len(chunk)
                if total > max_bytes:
                    raise PluginError("The file is larger than the size limit.", code="too_large")
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            response.close()
