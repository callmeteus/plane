# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The "Development" panel of a Jira issue (pull requests, branches, commits from GitHub, GitLab, Bitbucket...).

Jira Cloud serves it from the dev-status API its own issue view uses (not part of the documented REST API, but
stable for years and answered with the same Basic auth):

- ``GET /rest/dev-status/latest/issue/summary?issueId=<id>``: per data type (``pullrequest``, ``branch``,
  ``repository`` = commits, ``build``, ``review``, ``deployment-environment``) the ``overall.count`` and
  ``byInstanceType`` (``{"GitHub": {"count": 2, "name": "GitHub"}}``; the key is the application type: ``GitHub``,
  ``githube`` (GitHub Enterprise), ``GitLab``, ``bitbucket``, ``stash`` (Bitbucket Server)...);
- ``GET /rest/dev-status/latest/issue/detail?issueId=<id>&applicationType=<type>&dataType=<pullrequest|branch|
  repository>``: ``detail[]`` with ``pullRequests[]`` (``id`` "#12", ``name``, ``url``, ``status`` OPEN / MERGED /
  DECLINED, ``author {name, avatar}``, ``lastUpdate``, ``source/destination {branch, url}``, ``repositoryName``,
  ``repositoryUrl``), ``branches[]`` (``name``, ``url``, ``repository {name, url}``, ``lastCommit``) and
  ``repositories[]`` (``name``, ``url``, ``commits[]``: ``id`` (sha), ``displayId``, ``message``, ``url``,
  ``author {name, avatar}``, ``authorTimestamp``) and ``errors[]`` (a code host that did not answer).

Only the (application type, data type) pairs the summary counts are read, so an issue without development data costs
one request. ``repository`` is ``owner/repo`` from the repository URL (``group/subgroup/repo`` on GitLab,
``PROJECT/repo`` on Bitbucket Server), which is also how the GitHub integration names it.
"""

# Python imports
import re
from urllib.parse import urlparse

# Module imports
from plane.plugins.base import PluginError
from plane.plugins.importer import (
    DEV_BRANCH,
    DEV_COMMIT,
    DEV_PULL_REQUEST,
    DEVELOPMENT_PARTIAL,
    ExternalDevelopmentLink,
)


SUMMARY_PATH = "/rest/dev-status/latest/issue/summary"
DETAIL_PATH = "/rest/dev-status/latest/issue/detail"
DATA_TYPES = ("pullrequest", "branch", "repository")
APPLICATION_TYPE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
MAX_LINKS = 500

PULL_REQUEST_STATES = {"OPEN": "open", "MERGED": "merged", "DECLINED": "closed", "CLOSED": "closed", "DRAFT": "draft"}
# the part of a pull request / branch / commit URL after the repository
ITEM_PATH_RE = re.compile(
    r"^/?(?P<repo>[^/]+(?:/[^/]+)+?)/(?:-/)?"
    r"(?P<kind>pull|pulls|merge_requests|pull-requests|tree|branch|branches|commit|commits|src|browse)(?:/|$)",
    re.IGNORECASE,
)
BITBUCKET_SERVER_RE = re.compile(r"^projects/([^/]+)/repos/([^/]+)$", re.IGNORECASE)
NUMBER_RE = re.compile(r"/(?:pull|pulls|merge_requests|pull-requests)/(\d+)(?:/|$)", re.IGNORECASE)


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _str(value):
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def _count(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _http(url):
    url = _str(url)
    return url if url.lower().startswith(("https://", "http://")) else ""


def _clean_repo(path):
    path = path.strip("/")
    if path.lower().endswith(".git"):
        path = path[:-4]
    match = BITBUCKET_SERVER_RE.match(path)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    return path


def repository_from_url(url):
    """``owner/repo`` of a repository URL (``https://github.com/acme/web`` → ``acme/web``)."""
    url = _http(url)
    return _clean_repo(urlparse(url).path) if url else ""


def repository_from_item_url(url):
    """``owner/repo`` of a pull request / branch / commit URL."""
    url = _http(url)
    if not url:
        return ""
    match = ITEM_PATH_RE.match(urlparse(url).path)
    return _clean_repo(match.group("repo")) if match else ""


def _repository(repository_url, item_url, name):
    found = repository_from_url(repository_url) or repository_from_item_url(item_url)
    if "/" in found:
        return found
    name = _str(name)
    return name if "/" in name else (found or name)


def wanted_details(summary):
    """``[(application type, data type)]`` that have data, from the summary response."""
    pairs = []
    entries = _dict(_dict(summary).get("summary"))
    for data_type in DATA_TYPES:
        entry = _dict(entries.get(data_type))
        if not _count(_dict(entry.get("overall")).get("count")):
            continue
        for application_type, info in _dict(entry.get("byInstanceType")).items():
            if APPLICATION_TYPE_RE.match(str(application_type)) and _count(_dict(info).get("count")):
                pairs.append((str(application_type), data_type))
    return pairs


def _pull_request(raw, provider, parse_datetime):
    url = _http(raw.get("url"))
    number = _str(raw.get("id")).lstrip("#")
    if not number.isdigit():
        match = NUMBER_RE.search(urlparse(url).path) if url else None
        number = match.group(1) if match else number
    repository = _repository(raw.get("repositoryUrl"), url, raw.get("repositoryName"))
    status = _str(raw.get("status")).upper()
    state = PULL_REQUEST_STATES.get(status, "open" if not status else "")
    if state == "open" and raw.get("draft") is True:
        state = "draft"
    author = _dict(raw.get("author"))
    return ExternalDevelopmentLink(
        kind=DEV_PULL_REQUEST,
        repository=repository,
        external_id=number,
        url=url,
        title=_str(raw.get("name")),
        state=state,
        author_login=_str(author.get("name")),
        author_avatar_url=_http(author.get("avatar")),
        occurred_at=parse_datetime(raw.get("lastUpdate")),
        provider=provider,
        metadata={
            "source_branch": _str(_dict(raw.get("source")).get("branch")),
            "destination_branch": _str(_dict(raw.get("destination")).get("branch")),
        },
    )


def _branch(raw, provider, parse_datetime):
    url = _http(raw.get("url"))
    repo = _dict(raw.get("repository"))
    last = _dict(raw.get("lastCommit"))
    author = _dict(last.get("author"))
    name = _str(raw.get("name"))
    return ExternalDevelopmentLink(
        kind=DEV_BRANCH,
        repository=_repository(repo.get("url"), url, repo.get("name")),
        external_id=name,
        url=url,
        title=name,
        state="active",
        author_login=_str(author.get("name")),
        author_avatar_url=_http(author.get("avatar")),
        occurred_at=parse_datetime(last.get("authorTimestamp")),
        provider=provider,
    )


def _commit(raw, repo, provider, parse_datetime):
    url = _http(raw.get("url"))
    author = _dict(raw.get("author"))
    message = _str(raw.get("message"))
    return ExternalDevelopmentLink(
        kind=DEV_COMMIT,
        repository=_repository(repo.get("url"), url, repo.get("name")),
        external_id=_str(raw.get("id")) or _str(raw.get("displayId")),
        url=url,
        title=message.split("\n", 1)[0].strip(),
        author_login=_str(author.get("name")),
        author_avatar_url=_http(author.get("avatar")),
        occurred_at=parse_datetime(raw.get("authorTimestamp")),
        provider=provider,
        metadata={"merge": raw.get("merge") is True},
    )


def parse_detail(body, provider, parse_datetime):
    """The links of a detail response (any data type: a pull request response may list branches too)."""
    links = []
    for entry in _list(_dict(body).get("detail")):
        links += [_pull_request(raw, provider, parse_datetime) for raw in _list(entry.get("pullRequests"))]
        links += [_branch(raw, provider, parse_datetime) for raw in _list(entry.get("branches"))]
        for repo in _list(entry.get("repositories")):
            links += [_commit(raw, repo, provider, parse_datetime) for raw in _list(repo.get("commits"))]
    return [link for link in links if link.repository and link.external_id]


def detail_errors(body):
    """Messages of the code hosts that did not answer."""
    messages = []
    for error in _list(_dict(body).get("errors")):
        messages.append(_str(error.get("error")) or _str(error.get("message")) or "error")
    return messages


def fetch_development(client, issue_id, parse_datetime):
    """The :class:`ExternalDevelopmentLink` list of a Jira issue (see the module docstring). Raises ``PluginError``
    (code :data:`DEVELOPMENT_PARTIAL` when only some code hosts answered)."""
    summary = client.get_json(SUMMARY_PATH, params={"issueId": issue_id})
    links = []
    problems = []
    for application_type, data_type in wanted_details(summary):
        body = client.get_json(
            DETAIL_PATH, params={"issueId": issue_id, "applicationType": application_type, "dataType": data_type}
        )
        problems += detail_errors(body)
        name = ""
        for entry in _list(_dict(body).get("detail")):
            name = name or _str(_dict(entry.get("_instance")).get("name"))
        links += parse_detail(body, name or application_type, parse_datetime)
        if len(links) >= MAX_LINKS:
            break
    if problems:
        raise PluginError(", ".join(dict.fromkeys(problems))[:300], code=DEVELOPMENT_PARTIAL)
    return links[:MAX_LINKS]
