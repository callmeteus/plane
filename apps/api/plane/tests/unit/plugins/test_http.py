# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The plugin HTTP client: retries, Retry-After, auth errors, download size limit."""

from unittest.mock import MagicMock, patch

import pytest

from plane.plugins.base import PluginAuthError, PluginError, PluginRateLimitError
from plane.plugins.http import PluginHTTPClient

pytestmark = pytest.mark.unit


def _response(status_code, headers=None, body=None, chunks=None):
    response = MagicMock()
    response.status_code = status_code
    response.headers = headers or {}
    response.json.return_value = body or {}
    response.content = b"{}"
    response.iter_content.return_value = chunks or []
    return response


def _client(responses):
    sleeps = []
    client = PluginHTTPClient("https://api.example.com", headers={"Authorization": "Bearer t"}, sleep=sleeps.append)
    patcher = patch.object(client, "_send", side_effect=responses)
    return client, sleeps, patcher


def test_retries_429_with_retry_after():
    client, sleeps, patcher = _client([_response(429, {"Retry-After": "3"}), _response(200, body={"ok": 1})])
    with patcher as send:
        assert client.get_json("/x", params={"a": 1}) == {"ok": 1}
    assert sleeps == [3.0]
    assert send.call_args_list[0].args[1] == "https://api.example.com/x?a=1"
    assert send.call_args_list[0].args[2]["Authorization"] == "Bearer t"


def test_retry_after_is_capped_and_retries_run_out():
    client, sleeps, patcher = _client([_response(429, {"Retry-After": "9999"})] * 5)
    with patcher, pytest.raises(PluginRateLimitError):
        client.get_json("/x")
    assert sleeps == [60.0] * 4


def test_auth_and_other_errors():
    client, _, patcher = _client([_response(401)])
    with patcher, pytest.raises(PluginAuthError):
        client.get_json("/x")
    client, _, patcher = _client([_response(404)])
    with patcher, pytest.raises(PluginError) as error:
        client.get_json("/x")
    assert error.value.code == "http_404"


def test_backoff_on_server_errors():
    client, sleeps, patcher = _client([_response(503), _response(503), _response(200)])
    with patcher:
        client.get_json("/x")
    assert sleeps == [1.0, 2.0]


def test_download_enforces_the_size_limit():
    client, _, patcher = _client([_response(200, chunks=[b"a" * 10, b"b" * 10])])
    with patcher, pytest.raises(PluginError):
        client.download("https://files.example.com/f", max_bytes=15)
    client, _, patcher = _client([_response(200, chunks=[b"abc"])])
    with patcher:
        assert client.download("https://files.example.com/f", max_bytes=15) == b"abc"


def test_blocked_addresses_are_plugin_errors():
    client = PluginHTTPClient("http://127.0.0.1:9", sleep=lambda s: None)
    with pytest.raises(PluginError):
        client.get_json("/x")
