# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub development links: work item keys found in branches, commits and pull requests.

Like Jira, mentioning a work item key (``PROJ-12``, case-insensitive) in a branch name, a commit
message or a pull request title/body/head branch attaches that branch / commit / pull request to the
work item. Keys only resolve against projects of the workspace the GitHub installation is linked to,
so ``UTF-8`` or ``ISO-9001`` never link unless such a project and work item exist.

Webhooks are verified and queued by ``plane.app.views.workspace.github`` and processed here by
:func:`process_event` (from the ``plane.bgtasks.github_webhook_task`` Celery task). Every created or
updated link is reported to ``plane.utils.github_events``, which feeds the automation engine.
"""

# Python imports
import logging
import re
from urllib.parse import quote

# Django imports
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.text import slugify

# Module imports
from plane.db.models import (
    Issue,
    IssueDevelopmentLink,
    Project,
    WorkspaceGitHubInstallation,
    WorkspaceGitHubRepository,
)
from plane.utils.github_events import emit_development_event

logger = logging.getLogger("plane.worker")

# A project identifier (a letter then up to 11 letters/digits) + "-" + the work item sequence, not glued to
# other letters/digits on either side: "feature/PROJ-12-login", "Fix proj-12." and "[PROJ-12]" match;
# "XPROJ-12" (as PROJ-12), "PROJ-12a" and "PROJ-" do not.
WORK_ITEM_KEY_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]{0,11})-(\d{1,9})(?![A-Za-z0-9])")
# Keys looked at per text (a pull request body could list hundreds of tokens like "ISO-9001")
MAX_KEYS_PER_TEXT = 50

SUGGESTED_BRANCH_MAX_LENGTH = 60

PULL_REQUEST_ACTIONS = {
    "opened",
    "edited",
    "reopened",
    "synchronize",
    "ready_for_review",
    "converted_to_draft",
    "closed",
}

TITLE_MAX_LENGTH = 512
EXTERNAL_ID_MAX_LENGTH = 255


def find_work_item_keys(text):
    """``[(IDENTIFIER, sequence), ...]`` for every work item key in ``text``, uppercased and deduplicated."""
    if not isinstance(text, str) or not text:
        return []
    keys = []
    seen = set()
    for match in WORK_ITEM_KEY_RE.finditer(text):
        key = (match.group(1).upper(), int(match.group(2)))
        if key in seen:
            continue
        seen.add(key)
        keys.append(key)
        if len(keys) >= MAX_KEYS_PER_TEXT:
            break
    return keys


class WorkItemResolver:
    """Resolves keys to work items of one workspace, caching lookups for the duration of an event."""

    def __init__(self, workspace_id):
        self.workspace_id = workspace_id
        self._cache = {}

    def resolve(self, *texts):
        keys = []
        for text in texts:
            for key in find_work_item_keys(text):
                if key not in keys:
                    keys.append(key)
        missing = [key for key in keys if key not in self._cache]
        if missing:
            self._lookup(missing)
        issues = []
        seen = set()
        for key in keys:
            issue = self._cache.get(key)
            if issue is not None and issue.id not in seen:
                seen.add(issue.id)
                issues.append(issue)
        return issues

    def _lookup(self, keys):
        for key in keys:
            self._cache[key] = None
        identifiers = {identifier for identifier, _ in keys}
        projects = {
            project.id: project.identifier.upper()
            for project in Project.objects.filter(
                workspace_id=self.workspace_id, identifier__in=identifiers, archived_at__isnull=True
            ).only("id", "identifier")
        }
        if not projects:
            return
        sequences = {sequence for _, sequence in keys}
        # issue_objects leaves out deleted, archived, draft and intake (triage) work items
        issues = Issue.issue_objects.filter(
            workspace_id=self.workspace_id, project_id__in=list(projects), sequence_id__in=sequences
        ).select_related("project", "workspace")
        for issue in issues:
            key = (projects.get(issue.project_id), issue.sequence_id)
            if key in self._cache:
                self._cache[key] = issue


def suggested_branch_name(issue):
    """``PROJ-12-short-title-slug``: the key, then an ASCII slug of the title, at most 60 characters."""
    key = f"{issue.project.identifier}-{issue.sequence_id}"
    slug = slugify(issue.name or "").strip("-_")
    name = f"{key}-{slug}" if slug else key
    if len(name) <= SUGGESTED_BRANCH_MAX_LENGTH:
        return name
    cut = name[: SUGGESTED_BRANCH_MAX_LENGTH + 1]
    boundary = cut.rfind("-")
    if boundary > len(key):
        return cut[:boundary].rstrip("-_")
    return name[:SUGGESTED_BRANCH_MAX_LENGTH].rstrip("-_")


# ---------------------------------------------------------------------------
# Payload helpers (never trust the payload shape)
# ---------------------------------------------------------------------------


def _dict(value):
    return value if isinstance(value, dict) else {}


def _str(value):
    return value if isinstance(value, str) else ""


def _int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def parse_github_datetime(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        return parse_datetime(value)
    except ValueError:
        return None


def _first_line(text):
    return _str(text).strip().split("\n", 1)[0].strip()[:TITLE_MAX_LENGTH]


def _avatar_for(login, sender):
    if not login:
        return ""
    if login == _str(sender.get("login")):
        return _str(sender.get("avatar_url"))
    return f"https://github.com/{quote(login, safe='')}.png"


def _author_metadata(github_user):
    """``{"author_id": <GitHub user id>}`` when known: automations map it to the Plane user who signed in
    with that GitHub account (``Account.provider_account_id``), the event's actor."""
    author_id = _int(_dict(github_user).get("id"))
    return {"author_id": author_id} if author_id is not None else {}


def _branch_url(repository_html_url, branch):
    if not repository_html_url:
        return ""
    return f"{repository_html_url}/tree/{quote(branch, safe='/')}"


# ---------------------------------------------------------------------------
# Installations and repositories
# ---------------------------------------------------------------------------


class InstallationLinkError(Exception):
    """The installation can't be linked to the workspace (already linked to another one)."""


def _apply_installation_data(installation, data):
    account = _dict(data.get("account"))
    login = _str(account.get("login"))
    if login:
        installation.account_login = login[:255]
    account_type = _str(account.get("type"))
    if account_type in dict(WorkspaceGitHubInstallation.ACCOUNT_TYPE_CHOICES):
        installation.account_type = account_type
    if "avatar_url" in account:
        installation.account_avatar_url = _str(account.get("avatar_url"))
    selection = _str(data.get("repository_selection"))
    if selection in dict(WorkspaceGitHubInstallation.SELECTION_CHOICES):
        installation.repository_selection = selection
    if "suspended_at" in data:
        installation.suspended_at = parse_github_datetime(data.get("suspended_at"))


@transaction.atomic
def link_installation(workspace, data, user=None):
    """Link (or refresh) the installation described by ``data`` (GitHub's installation object).

    A workspace has one installation: linking a new one unlinks the previous one (its development links
    stay on the work items). Raises :class:`InstallationLinkError` when another workspace holds it.
    """
    installation_id = _int(data.get("id"))
    if installation_id is None:
        raise InstallationLinkError("Invalid installation")
    installation = (
        WorkspaceGitHubInstallation.objects.select_for_update().filter(installation_id=installation_id).first()
    )
    if installation is not None and installation.workspace_id != workspace.id:
        raise InstallationLinkError("Installation linked to another workspace")
    for previous in WorkspaceGitHubInstallation.objects.filter(workspace=workspace).exclude(
        installation_id=installation_id
    ):
        previous.delete(soft=False)
    if installation is None:
        installation = WorkspaceGitHubInstallation(
            workspace=workspace, installation_id=installation_id, installed_by=user
        )
    _apply_installation_data(installation, data)
    installation.save()
    return installation


def _upsert_repository(installation, repo):
    repository_id = _int(repo.get("id"))
    full_name = _str(repo.get("full_name"))[:255]
    if repository_id is None or not full_name:
        return None
    html_url = _str(repo.get("html_url")) or f"https://github.com/{full_name}"
    private = bool(repo.get("private"))
    repository = WorkspaceGitHubRepository.objects.filter(
        installation=installation, repository_id=repository_id
    ).first()
    if repository is None:
        try:
            with transaction.atomic():
                return WorkspaceGitHubRepository.objects.create(
                    installation=installation,
                    repository_id=repository_id,
                    full_name=full_name,
                    html_url=html_url,
                    private=private,
                )
        except IntegrityError:
            repository = WorkspaceGitHubRepository.objects.filter(
                installation=installation, repository_id=repository_id
            ).first()
            if repository is None:
                raise
    if (repository.full_name, repository.html_url, repository.private) != (full_name, html_url, private):
        repository.full_name = full_name
        repository.html_url = html_url
        repository.private = private
        repository.save(update_fields=["full_name", "html_url", "private", "updated_at"])
    return repository


def replace_repositories(installation, repositories):
    """Make the stored repositories match ``repositories`` (GitHub repository objects)."""
    keep = set()
    for repo in repositories:
        repository = _upsert_repository(installation, _dict(repo))
        if repository is not None:
            keep.add(repository.id)
    WorkspaceGitHubRepository.objects.filter(installation=installation).exclude(id__in=keep).delete(soft=False)


def sync_installation(installation):
    """Refresh the account details and the repository list from GitHub. Raises ``GitHubAppError``."""
    from plane.utils.github_app import get_installation, list_installation_repositories

    data = get_installation(installation.installation_id)
    if data is not None:
        _apply_installation_data(installation, data)
        installation.save()
    replace_repositories(installation, list_installation_repositories(installation.installation_id))
    return installation


# ---------------------------------------------------------------------------
# Development links
# ---------------------------------------------------------------------------


def _upsert_link(issue, kind, repository_full_name, external_id, values, repository=None):
    """Create or update the link; returns ``(link, created)``."""
    lookup = {
        "issue": issue,
        "kind": kind,
        "repository_full_name": repository_full_name,
        "external_id": external_id[:EXTERNAL_ID_MAX_LENGTH],
    }
    link = IssueDevelopmentLink.objects.filter(**lookup).first()
    if link is None:
        try:
            with transaction.atomic():
                link = IssueDevelopmentLink(
                    **lookup, project=issue.project, workspace_id=issue.workspace_id, repository=repository, **values
                )
                link.save()
            return link, True
        except IntegrityError:
            link = IssueDevelopmentLink.objects.filter(**lookup).first()
            if link is None:
                raise
    for field, value in values.items():
        if field == "metadata":
            value = {**(link.metadata or {}), **value}
        setattr(link, field, value)
    if repository is not None:
        link.repository = repository
    link.save()
    return link, False


def _existing_links(installation, kind, repository_full_name, external_id):
    return IssueDevelopmentLink.objects.filter(
        workspace_id=installation.workspace_id,
        kind=kind,
        repository_full_name=repository_full_name,
        external_id=external_id[:EXTERNAL_ID_MAX_LENGTH],
        issue__deleted_at__isnull=True,
    ).select_related("issue", "project")


def _emit(installation, link, action):
    emit_development_event(installation.workspace, link.issue, link.kind, action, link)


def _repository_context(installation, payload):
    repo = _dict(payload.get("repository"))
    full_name = _str(repo.get("full_name"))[:255]
    if not full_name:
        return None, "", ""
    repository = _upsert_repository(installation, repo)
    html_url = _str(repo.get("html_url")) or f"https://github.com/{full_name}"
    return repository, full_name, html_url


def _upsert_branch(installation, resolver, repository, full_name, html_url, branch, sender, occurred_at, action):
    for issue in resolver.resolve(branch):
        link, created = _upsert_link(
            issue,
            IssueDevelopmentLink.KIND_BRANCH,
            full_name,
            branch,
            {
                "url": _branch_url(html_url, branch),
                "title": branch[:TITLE_MAX_LENGTH],
                "state": IssueDevelopmentLink.STATE_ACTIVE,
                "author_login": _str(sender.get("login"))[:255],
                "author_avatar_url": _str(sender.get("avatar_url")),
                "occurred_at": occurred_at,
                "metadata": _author_metadata(sender),
            },
            repository=repository,
        )
        _emit(installation, link, "created" if created else action)


def _mark_branch_deleted(installation, full_name, branch):
    for link in _existing_links(installation, IssueDevelopmentLink.KIND_BRANCH, full_name, branch):
        if link.state == IssueDevelopmentLink.STATE_DELETED:
            continue
        link.state = IssueDevelopmentLink.STATE_DELETED
        link.save(update_fields=["state", "updated_at"])
        _emit(installation, link, "deleted")


def handle_create(installation, payload):
    if payload.get("ref_type") != "branch":
        return
    branch = _str(payload.get("ref"))
    repository, full_name, html_url = _repository_context(installation, payload)
    if not branch or not full_name:
        return
    resolver = WorkItemResolver(installation.workspace_id)
    sender = _dict(payload.get("sender"))
    _upsert_branch(installation, resolver, repository, full_name, html_url, branch, sender, timezone.now(), "created")


def handle_delete(installation, payload):
    if payload.get("ref_type") != "branch":
        return
    branch = _str(payload.get("ref"))
    full_name = _str(_dict(payload.get("repository")).get("full_name"))
    if branch and full_name:
        _mark_branch_deleted(installation, full_name, branch)


def handle_push(installation, payload):
    ref = _str(payload.get("ref"))
    if not ref.startswith("refs/heads/"):
        return  # tags
    branch = ref[len("refs/heads/") :]
    repository, full_name, html_url = _repository_context(installation, payload)
    if not branch or not full_name:
        return
    if payload.get("deleted") is True:
        _mark_branch_deleted(installation, full_name, branch)
        return

    resolver = WorkItemResolver(installation.workspace_id)
    sender = _dict(payload.get("sender"))
    head_commit = _dict(payload.get("head_commit"))
    pushed_at = parse_github_datetime(head_commit.get("timestamp")) or timezone.now()
    _upsert_branch(installation, resolver, repository, full_name, html_url, branch, sender, pushed_at, "pushed")
    # Jira links the commits pushed to a branch named after a work item to that work item too
    branch_issues = resolver.resolve(branch)

    commits = payload.get("commits")
    if not isinstance(commits, list):
        return
    for commit in commits:
        commit = _dict(commit)
        if commit.get("distinct") is False:
            continue
        sha = _str(commit.get("id"))
        if not re.fullmatch(r"[0-9a-fA-F]{7,64}", sha):
            continue
        message = _str(commit.get("message"))
        issues = {issue.id: issue for issue in resolver.resolve(message)}
        for issue in branch_issues:
            issues.setdefault(issue.id, issue)
        if not issues:
            continue
        author = _dict(commit.get("author"))
        login = _str(author.get("username")) or _str(sender.get("login"))
        for issue in issues.values():
            link, _ = _upsert_link(
                issue,
                IssueDevelopmentLink.KIND_COMMIT,
                full_name,
                sha,
                {
                    "url": _str(commit.get("url")) or f"{html_url}/commit/{sha}",
                    "title": _first_line(message),
                    "state": "",
                    "author_login": login[:255],
                    "author_avatar_url": _avatar_for(login, sender),
                    "occurred_at": parse_github_datetime(commit.get("timestamp")) or pushed_at,
                    "metadata": {
                        "branch": branch,
                        "author_name": _str(author.get("name"))[:255],
                        # commits only carry a login; the id is known when the pusher is the author
                        **(_author_metadata(sender) if login and login == _str(sender.get("login")) else {}),
                    },
                },
                repository=repository,
            )
            _emit(installation, link, "pushed")


def pull_request_state(pull_request):
    if pull_request.get("merged") is True or pull_request.get("merged_at"):
        return IssueDevelopmentLink.STATE_MERGED
    if pull_request.get("state") == "closed":
        return IssueDevelopmentLink.STATE_CLOSED
    if pull_request.get("draft") is True:
        return IssueDevelopmentLink.STATE_DRAFT
    return IssueDevelopmentLink.STATE_OPEN


def handle_pull_request(installation, payload):
    action = _str(payload.get("action"))
    if action not in PULL_REQUEST_ACTIONS:
        return
    pull_request = _dict(payload.get("pull_request"))
    number = _int(pull_request.get("number"))
    repository, full_name, html_url = _repository_context(installation, payload)
    if number is None or not full_name:
        return

    state = pull_request_state(pull_request)
    event_action = "merged" if action == "closed" and state == IssueDevelopmentLink.STATE_MERGED else action
    title = _str(pull_request.get("title"))
    body = _str(pull_request.get("body"))
    head = _dict(pull_request.get("head"))
    base = _dict(pull_request.get("base"))
    head_ref = _str(head.get("ref"))
    user = _dict(pull_request.get("user"))
    values = {
        "url": _str(pull_request.get("html_url")) or f"{html_url}/pull/{number}",
        "title": title.strip()[:TITLE_MAX_LENGTH],
        "state": state,
        "author_login": _str(user.get("login"))[:255],
        "author_avatar_url": _str(user.get("avatar_url")),
        "occurred_at": parse_github_datetime(pull_request.get("updated_at"))
        or parse_github_datetime(pull_request.get("created_at"))
        or timezone.now(),
        "metadata": {
            "number": number,
            "head_ref": head_ref,
            "base_ref": _str(base.get("ref")),
            "created_at": _str(pull_request.get("created_at")),
            "merged_at": _str(pull_request.get("merged_at")),
            "closed_at": _str(pull_request.get("closed_at")),
            **_author_metadata(user),
            **{
                field: pull_request[field]
                for field in ("additions", "deletions", "changed_files", "commits")
                if _int(pull_request.get(field)) is not None
            },
        },
    }

    touched = set()
    resolver = WorkItemResolver(installation.workspace_id)
    for issue in resolver.resolve(title, body, head_ref):
        link, created = _upsert_link(
            issue, IssueDevelopmentLink.KIND_PULL_REQUEST, full_name, str(number), values, repository=repository
        )
        touched.add(link.id)
        _emit(installation, link, event_action)
    # Links whose key was edited out stay (as in Jira) and keep following the pull request
    for link in _existing_links(installation, IssueDevelopmentLink.KIND_PULL_REQUEST, full_name, str(number)):
        if link.id in touched:
            continue
        link, _ = _upsert_link(
            link.issue, IssueDevelopmentLink.KIND_PULL_REQUEST, full_name, str(number), values, repository=repository
        )
        _emit(installation, link, event_action)


def handle_installation(installation, payload):
    action = _str(payload.get("action"))
    data = _dict(payload.get("installation"))
    if action == "deleted":
        installation.delete(soft=False)
        return
    if action == "suspend":
        _apply_installation_data(installation, data)
        installation.suspended_at = installation.suspended_at or timezone.now()
        installation.save()
        return
    if action == "unsuspend":
        _apply_installation_data(installation, data)
        installation.suspended_at = None
        installation.save()
        return
    # created / new_permissions_accepted: nothing to change


def handle_installation_repositories(installation, payload):
    data = _dict(payload.get("installation"))
    selection = _str(data.get("repository_selection")) or _str(payload.get("repository_selection"))
    if (
        selection in dict(WorkspaceGitHubInstallation.SELECTION_CHOICES)
        and selection != installation.repository_selection
    ):
        installation.repository_selection = selection
        installation.save(update_fields=["repository_selection", "updated_at"])
    added = payload.get("repositories_added")
    if isinstance(added, list):
        for repo in added:
            _upsert_repository(installation, _dict(repo))
    removed = payload.get("repositories_removed")
    if isinstance(removed, list):
        ids = [_int(_dict(repo).get("id")) for repo in removed]
        ids = [repository_id for repository_id in ids if repository_id is not None]
        if ids:
            WorkspaceGitHubRepository.objects.filter(installation=installation, repository_id__in=ids).delete(
                soft=False
            )


EVENT_HANDLERS = {
    "create": handle_create,
    "delete": handle_delete,
    "push": handle_push,
    "pull_request": handle_pull_request,
    "installation": handle_installation,
    "installation_repositories": handle_installation_repositories,
}
INSTALLATION_EVENTS = {"installation", "installation_repositories"}


def installation_id_of(payload):
    return _int(_dict(_dict(payload).get("installation")).get("id"))


def linked_installation(payload):
    """The workspace installation the payload belongs to, or None (unknown installations are ignored)."""
    installation_id = installation_id_of(payload)
    if installation_id is None:
        return None
    return (
        WorkspaceGitHubInstallation.objects.filter(installation_id=installation_id).select_related("workspace").first()
    )


def process_event(event, payload):
    """Apply one webhook delivery. Returns a short status string; never raises on odd payloads."""
    handler = EVENT_HANDLERS.get(event)
    if handler is None or not isinstance(payload, dict):
        return "ignored"
    installation = linked_installation(payload)
    if installation is None:
        return "unknown_installation"
    if installation.suspended_at is not None and event not in INSTALLATION_EVENTS:
        return "suspended"
    try:
        handler(installation, payload)
    except Exception:
        logger.exception("GitHub webhook processing failed", extra={"event": event})
        return "error"
    return "processed"
