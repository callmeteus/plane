# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The plugin HTTP client: retries, Retry-After, auth errors, download size limit."""

from unittest.mock import MagicMock, patch

import pytest
import requests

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


# ----------------------------------------------------------------------------------------------------------------
# Redirects: every hop SSRF-checked, credentials kept on the requested origin
# ----------------------------------------------------------------------------------------------------------------

SECRET_HEADERS = {
    "Authorization": "Bearer t",
    "Proxy-Authorization": "Basic p",
    "Cookie": "session=s",
    "X-Api-Key": "k",
}


class _KeyClient(PluginHTTPClient):
    sensitive_headers = ("x-api-key",)


def _hop(status, location=None):
    return _response(status, {"Location": location} if location else {})


def _follow(client, hops, method="GET", url="https://api.example.com/files/1", **kwargs):
    with patch("plane.plugins.http.pinned_fetch", side_effect=hops) as fetch:
        response = client._send(method, url, {**client.headers}, **kwargs)
    return response, fetch.call_args_list


def test_same_origin_redirects_keep_the_credentials():
    client = _KeyClient("https://api.example.com", headers=SECRET_HEADERS)
    hops = [_hop(302, "/files/1/v2"), _hop(307, "https://API.example.com:443/files/1/v3"), _hop(200)]
    response, calls = _follow(client, hops)
    assert response.status_code == 200
    assert [c.args[1] for c in calls] == [
        "https://api.example.com/files/1",
        "https://api.example.com/files/1/v2",
        "https://API.example.com:443/files/1/v3",
    ]
    for call in calls:
        assert {k: call.kwargs["headers"].get(k) for k in SECRET_HEADERS} == SECRET_HEADERS
    assert all(hop.close.called for hop in hops[:2])


@pytest.mark.parametrize(
    "location",
    [
        "https://files.example-cdn.com/f/1?sig=x",  # another host
        "https://api.example.com:8443/files/1",  # another port
        "http://api.example.com/files/1",  # downgraded scheme
    ],
)
def test_cross_origin_redirects_drop_the_credentials_for_the_rest_of_the_chain(location):
    client = _KeyClient("https://api.example.com", headers=SECRET_HEADERS)
    # leaves the origin, then comes back to it: the credentials never come back
    hops = [_hop(302, location), _hop(302, "https://api.example.com/files/1/again"), _hop(200)]
    _, calls = _follow(client, hops)
    first, *rest = [c.kwargs["headers"] for c in calls]
    assert {k: first.get(k) for k in SECRET_HEADERS} == SECRET_HEADERS
    assert len(rest) == 2
    for headers in rest:
        assert not {k.lower() for k in headers} & {k.lower() for k in SECRET_HEADERS}
        assert headers["User-Agent"] == "Plane-Plugin" and headers["Accept"] == "application/json"


def test_credential_headers_of_the_base_client():
    client = PluginHTTPClient("https://api.example.com", headers={**SECRET_HEADERS, "authorization": "lower"})
    _, calls = _follow(client, [_hop(302, "https://s3.amazonaws.com/b/f"), _hop(200)])
    # Authorization / Proxy-Authorization / Cookie (any case) are always dropped; X-Api-Key is not declared here
    assert set(calls[1].kwargs["headers"]) == {"User-Agent", "Accept", "X-Api-Key"}


def test_see_other_turns_a_post_into_a_get_without_the_body():
    client = PluginHTTPClient("https://api.example.com", headers={"Authorization": "Bearer t"})
    hops = [_hop(303, "/result"), _hop(200)]
    _, calls = _follow(client, hops, method="POST", url="https://api.example.com/jobs", data="{}", stream=True)
    assert [c.args[0] for c in calls] == ["POST", "GET"]
    assert "data" in calls[0].kwargs and "data" not in calls[1].kwargs
    assert calls[1].kwargs["stream"] is True


def test_redirects_to_private_addresses_are_blocked():
    from plane.utils.url_security import pinned_fetch as real_pinned_fetch

    client = PluginHTTPClient("https://api.example.com", headers={"Authorization": "Bearer t"}, max_retries=0)
    seen = []

    def fetch(method, url, **kwargs):
        seen.append(url)
        if url.startswith("https://api.example.com"):
            return _hop(302, "http://127.0.0.1:8000/admin")
        return real_pinned_fetch(method, url, **kwargs)

    with patch("plane.plugins.http.pinned_fetch", side_effect=fetch), pytest.raises(PluginError) as error:
        client.get_json("/x")
    assert "not allowed" in error.value.message
    assert seen == ["https://api.example.com/x", "http://127.0.0.1:8000/admin"]


def test_max_redirects_is_respected():
    client = PluginHTTPClient("https://api.example.com", max_retries=0)
    with patch("plane.plugins.http.pinned_fetch", side_effect=lambda *a, **k: _hop(302, "/loop")) as fetch:
        with pytest.raises(requests.TooManyRedirects):
            client._send("GET", "https://api.example.com/x", {})
        assert fetch.call_count == client.max_redirects + 1
        fetch.reset_mock()
        with pytest.raises(PluginError):
            client.get_json("/x")
        assert fetch.call_count == client.max_redirects + 1

    # exactly max_redirects redirects, then a 200: followed
    hops = [_hop(302, f"/r{i}") for i in range(client.max_redirects)] + [_hop(200)]
    response, calls = _follow(client, hops)
    assert response.status_code == 200 and len(calls) == client.max_redirects + 1
