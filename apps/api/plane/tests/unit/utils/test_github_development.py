# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub development links: key detection, resolution and webhook event processing.

Events are applied with ``process_event`` (what the Celery task runs); the webhook view itself is
covered by ``tests/contract/app/test_github_integration_app.py``.
"""

import hashlib
import hmac
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.utils import timezone

from plane.db.models import (
    Issue,
    IssueDevelopmentLink,
    Project,
    Workspace,
    WorkspaceGitHubInstallation,
    WorkspaceGitHubRepository,
)
from plane.utils.github_app import verify_webhook_signature
from plane.utils.github_development import (
    WorkItemResolver,
    find_work_item_keys,
    process_event,
    suggested_branch_name,
)

INSTALLATION_ID = 4242
REPO = {"id": 99, "full_name": "acme/api", "html_url": "https://github.com/acme/api", "private": True}
SENDER = {"login": "octocat", "avatar_url": "https://avatars.example/octocat"}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestFindWorkItemKeys:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("PROJ-12", [("PROJ", 12)]),
            ("proj-12", [("PROJ", 12)]),
            ("feature/Proj-12-login-page", [("PROJ", 12)]),
            ("[PROJ-12] Fix login", [("PROJ", 12)]),
            ("Fixes PROJ-12.", [("PROJ", 12)]),
            ("PROJ-12, PROJ-13 and web-7", [("PROJ", 12), ("PROJ", 13), ("WEB", 7)]),
            ("PROJ-12 again PROJ-12 and proj-12", [("PROJ", 12)]),
            ("PROJ_X-3", [("X", 3)]),
            ("A1B2-5", [("A1B2", 5)]),
        ],
    )
    def test_finds_keys(self, text, expected):
        assert find_work_item_keys(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "",
            None,
            "PROJ-",
            "PROJ-12a",
            "PROJ12",
            "-12",
            "12-34",
            "ABCDEFGHIJKLM-1",  # 13 characters: longer than any project identifier
            "PROJ-1234567890",  # 10 digits
            "x9PROJ-",
        ],
    )
    def test_ignores_non_keys(self, text):
        assert find_work_item_keys(text) == []

    def test_glued_prefix_is_not_a_key_boundary(self):
        # "XPROJ-12" is the key XPROJ-12, never PROJ-12
        assert find_work_item_keys("XPROJ-12") == [("XPROJ", 12)]

    def test_caps_the_number_of_keys(self):
        text = " ".join(f"ISO-{n}" for n in range(1, 200))
        assert len(find_work_item_keys(text)) == 50


@pytest.mark.unit
class TestSuggestedBranchName:
    def _issue(self, name, identifier="PROJ", sequence=12):
        return SimpleNamespace(name=name, sequence_id=sequence, project=SimpleNamespace(identifier=identifier))

    def test_key_and_ascii_slug(self):
        assert suggested_branch_name(self._issue("Corrigir ação do Login!")) == "PROJ-12-corrigir-acao-do-login"

    def test_empty_title_is_just_the_key(self):
        assert suggested_branch_name(self._issue("   ")) == "PROJ-12"
        assert suggested_branch_name(self._issue("🚀🚀")) == "PROJ-12"

    def test_long_titles_are_cut_on_a_word_boundary(self):
        name = suggested_branch_name(self._issue("word " * 40))
        assert len(name) <= 60
        assert name.startswith("PROJ-12-word-")
        assert not name.endswith("-")
        assert name.endswith("word")


@pytest.mark.unit
class TestWebhookSignature:
    def _sign(self, body, secret="s3cret"):
        return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    def test_valid(self):
        assert verify_webhook_signature(b'{"a":1}', self._sign(b'{"a":1}'), "s3cret") is True

    @pytest.mark.parametrize(
        "header",
        ["", "sha1=abc", "sha256=", "sha256=deadbeef", None],
    )
    def test_invalid_headers(self, header):
        assert verify_webhook_signature(b"{}", header, "s3cret") is False

    def test_wrong_secret_or_body(self):
        assert verify_webhook_signature(b"{}", self._sign(b"{}", "other"), "s3cret") is False
        assert verify_webhook_signature(b'{"x":1}', self._sign(b"{}"), "s3cret") is False

    def test_no_secret(self):
        assert verify_webhook_signature(b"{}", self._sign(b"{}", ""), "") is False


# ---------------------------------------------------------------------------
# Database-backed resolution and event processing
# ---------------------------------------------------------------------------


def _issue(project, name):
    issue = Issue(name=name, project=project, workspace=project.workspace)
    issue.save()
    return issue


@pytest.fixture
def project(db, workspace):
    return Project.objects.create(name="Project", identifier="PROJ", workspace=workspace)


@pytest.fixture
def issues(project):
    # sequence ids 1..3
    return [_issue(project, f"Work item {n}") for n in range(1, 4)]


@pytest.fixture
def installation(db, workspace):
    return WorkspaceGitHubInstallation.objects.create(
        workspace=workspace, installation_id=INSTALLATION_ID, account_login="acme", account_type="Organization"
    )


def _payload(**extra):
    return {"installation": {"id": INSTALLATION_ID}, "repository": dict(REPO), "sender": dict(SENDER), **extra}


def _links(issue, kind):
    return list(IssueDevelopmentLink.objects.filter(issue=issue, kind=kind))


@pytest.mark.unit
@pytest.mark.django_db
class TestResolution:
    def test_resolves_only_existing_work_items_of_the_workspace(self, workspace, project, issues, create_user):
        other_workspace = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        other_project = Project.objects.create(name="Other", identifier="OTHER", workspace=other_workspace)
        _issue(other_project, "Not ours")

        resolver = WorkItemResolver(workspace.id)
        resolved = resolver.resolve("proj-1 PROJ-3 PROJ-99 OTHER-1 UTF-8 ISO-9001")
        assert [issue.id for issue in resolved] == [issues[0].id, issues[2].id]

    def test_archived_deleted_and_draft_work_items_are_skipped(self, workspace, issues):
        Issue.all_objects.filter(pk=issues[0].pk).update(archived_at=timezone.now().date())
        Issue.all_objects.filter(pk=issues[1].pk).update(deleted_at=timezone.now())
        Issue.all_objects.filter(pk=issues[2].pk).update(is_draft=True)
        assert WorkItemResolver(workspace.id).resolve("PROJ-1 PROJ-2 PROJ-3") == []

    def test_archived_project_is_skipped(self, workspace, project, issues):
        Project.objects.filter(pk=project.pk).update(archived_at=timezone.now())
        assert WorkItemResolver(workspace.id).resolve("PROJ-1") == []

    def test_false_positive_without_a_matching_project(self, workspace, issues):
        assert WorkItemResolver(workspace.id).resolve("Use UTF-8 and ISO-9001, see RFC-2616") == []


@pytest.mark.unit
@pytest.mark.django_db
class TestBranchEvents:
    def test_create_and_delete_branch(self, installation, issues):
        assert process_event("create", _payload(ref="feature/proj-1-login", ref_type="branch")) == "processed"
        [link] = _links(issues[0], "branch")
        assert (link.title, link.external_id, link.state) == ("feature/proj-1-login", "feature/proj-1-login", "active")
        assert link.url == "https://github.com/acme/api/tree/feature/proj-1-login"
        assert link.repository_full_name == "acme/api"
        assert link.repository == WorkspaceGitHubRepository.objects.get(repository_id=99)
        assert link.author_login == "octocat"
        assert link.workspace_id == installation.workspace_id

        process_event("delete", _payload(ref="feature/proj-1-login", ref_type="branch"))
        link.refresh_from_db()
        assert link.state == "deleted"

        # recreated: active again, still one link
        process_event("create", _payload(ref="feature/proj-1-login", ref_type="branch"))
        assert [link.state for link in _links(issues[0], "branch")] == ["active"]

    def test_tags_and_branches_without_keys_are_ignored(self, installation, issues):
        process_event("create", _payload(ref="PROJ-1", ref_type="tag"))
        process_event("create", _payload(ref="main", ref_type="branch"))
        assert not IssueDevelopmentLink.objects.exists()


@pytest.mark.unit
@pytest.mark.django_db
class TestPushEvents:
    def _commit(self, sha, message, **extra):
        return {
            "id": sha,
            "message": message,
            "url": f"https://github.com/acme/api/commit/{sha}",
            "timestamp": "2026-12-09T10:00:00-03:00",
            "author": {"name": "Mona", "email": "mona@example.com", "username": "mona"},
            "distinct": True,
            **extra,
        }

    def test_commits_link_by_message_and_branch(self, installation, issues):
        payload = _payload(
            ref="refs/heads/PROJ-1-login",
            deleted=False,
            commits=[
                self._commit("a" * 40, "PROJ-2 add form\n\nlong body PROJ-3"),
                self._commit("b" * 40, "no key here"),
                self._commit("c" * 40, "PROJ-2 duplicate", distinct=False),
            ],
            head_commit={"timestamp": "2026-12-09T10:00:00-03:00"},
        )
        assert process_event("push", payload) == "processed"

        # the branch is linked to PROJ-1, and every commit pushed to it too
        [branch] = _links(issues[0], "branch")
        assert branch.state == "active"
        assert sorted(link.external_id for link in _links(issues[0], "commit")) == ["a" * 40, "b" * 40]
        # commit message keys (first line or body)
        [commit] = _links(issues[1], "commit")
        assert commit.title == "PROJ-2 add form"
        assert commit.author_login == "mona"
        assert commit.author_avatar_url == "https://github.com/mona.png"
        assert commit.metadata["branch"] == "PROJ-1-login"
        assert commit.occurred_at.isoformat() == "2026-12-09T13:00:00+00:00"
        assert [link.external_id for link in _links(issues[2], "commit")] == ["a" * 40]
        # non-distinct commits are skipped
        assert not IssueDevelopmentLink.objects.filter(external_id="c" * 40).exists()

        # redelivering the same push does not duplicate anything
        process_event("push", payload)
        assert IssueDevelopmentLink.objects.filter(kind="commit").count() == 4

    def test_sender_is_the_author_fallback(self, installation, issues):
        commit = self._commit("d" * 40, "PROJ-1 fix")
        commit["author"] = {"name": "Someone"}
        process_event("push", _payload(ref="refs/heads/main", commits=[commit]))
        [link] = _links(issues[0], "commit")
        assert (link.author_login, link.author_avatar_url) == ("octocat", SENDER["avatar_url"])
        assert not IssueDevelopmentLink.objects.filter(kind="branch").exists()

    def test_deleted_push_marks_the_branch_deleted(self, installation, issues):
        process_event("push", _payload(ref="refs/heads/PROJ-1", commits=[]))
        process_event("push", _payload(ref="refs/heads/PROJ-1", deleted=True, commits=[]))
        assert [link.state for link in _links(issues[0], "branch")] == ["deleted"]

    def test_tag_pushes_are_ignored(self, installation, issues):
        process_event("push", _payload(ref="refs/tags/PROJ-1", commits=[self._commit("e" * 40, "PROJ-1")]))
        assert not IssueDevelopmentLink.objects.exists()


@pytest.mark.unit
@pytest.mark.django_db
class TestPullRequestEvents:
    def _pr(self, **extra):
        return {
            "number": 7,
            "title": "PROJ-1 Login page",
            "body": "Also touches proj-2",
            "html_url": "https://github.com/acme/api/pull/7",
            "state": "open",
            "draft": False,
            "merged": False,
            "merged_at": None,
            "user": {"login": "mona", "avatar_url": "https://avatars.example/mona"},
            "head": {"ref": "feature/PROJ-3-login"},
            "base": {"ref": "main"},
            "created_at": "2026-12-09T10:00:00Z",
            "updated_at": "2026-12-09T11:00:00Z",
            "additions": 10,
            "deletions": 2,
            **extra,
        }

    def _event(self, action, **pr):
        return _payload(action=action, number=7, pull_request=self._pr(**pr))

    def test_states_through_the_lifecycle(self, installation, issues):
        process_event("pull_request", self._event("opened", draft=True))
        links = {link.issue_id: link for link in IssueDevelopmentLink.objects.filter(kind="pull_request")}
        # title, body and head branch keys
        assert set(links) == {issues[0].id, issues[1].id, issues[2].id}
        link = links[issues[0].id]
        assert (link.state, link.external_id, link.title, link.author_login) == (
            "draft",
            "7",
            "PROJ-1 Login page",
            "mona",
        )
        assert link.metadata["base_ref"] == "main"
        assert link.metadata["head_ref"] == "feature/PROJ-3-login"
        assert link.metadata["additions"] == 10

        process_event("pull_request", self._event("ready_for_review"))
        link.refresh_from_db()
        assert link.state == "open"

        process_event("pull_request", self._event("closed", state="closed"))
        link.refresh_from_db()
        assert link.state == "closed"

        process_event("pull_request", self._event("reopened"))
        link.refresh_from_db()
        assert link.state == "open"

        process_event(
            "pull_request",
            self._event("closed", state="closed", merged=True, merged_at="2026-12-09T12:00:00Z"),
        )
        assert set(IssueDevelopmentLink.objects.filter(kind="pull_request").values_list("state", flat=True)) == {
            "merged"
        }
        assert IssueDevelopmentLink.objects.filter(kind="pull_request").count() == 3

    def test_edited_keeps_links_whose_key_was_removed(self, installation, issues):
        process_event("pull_request", self._event("opened", body="", head={"ref": "x"}))
        assert [link.issue_id for link in IssueDevelopmentLink.objects.filter(kind="pull_request")] == [issues[0].id]

        process_event("pull_request", self._event("edited", title="Renamed, now PROJ-2", body="", head={"ref": "x"}))
        links = {link.issue_id: link for link in IssueDevelopmentLink.objects.filter(kind="pull_request")}
        assert set(links) == {issues[0].id, issues[1].id}
        # the old link stays and follows the pull request
        assert links[issues[0].id].title == "Renamed, now PROJ-2"

    def test_unknown_actions_are_ignored(self, installation, issues):
        process_event("pull_request", self._event("labeled"))
        assert not IssueDevelopmentLink.objects.exists()

    def test_hook_is_called_for_each_link(self, installation, issues):
        with patch("plane.utils.github_development.emit_development_event") as emit:
            process_event(
                "pull_request",
                self._event("closed", state="closed", merged=True, merged_at="2026-12-09T12:00:00Z", body=""),
            )
        calls = {(call.args[1].id, call.args[2], call.args[3]) for call in emit.call_args_list}
        assert calls == {(issues[0].id, "pull_request", "merged"), (issues[2].id, "pull_request", "merged")}
        assert all(call.args[0] == installation.workspace for call in emit.call_args_list)

    def test_a_failing_hook_never_breaks_processing(self, installation, issues):
        with patch("plane.utils.github_events.on_development_event", side_effect=RuntimeError("boom")):
            assert process_event("pull_request", self._event("opened")) == "processed"
        assert IssueDevelopmentLink.objects.filter(kind="pull_request").count() == 3


@pytest.mark.unit
@pytest.mark.django_db
class TestInstallationEvents:
    def test_unknown_installation_is_ignored(self, workspace, issues):
        payload = _payload(ref="PROJ-1", ref_type="branch")
        payload["installation"] = {"id": 1}
        assert process_event("create", payload) == "unknown_installation"
        assert not IssueDevelopmentLink.objects.exists()

    def test_odd_payloads_never_raise(self, installation):
        assert process_event("push", {"installation": {"id": INSTALLATION_ID}, "ref": 5, "commits": "x"}) == (
            "processed"
        )
        assert process_event("pull_request", {"installation": {"id": INSTALLATION_ID}, "action": []}) == "processed"
        assert process_event("push", ["not", "a", "dict"]) == "ignored"
        assert process_event("gollum", {"installation": {"id": INSTALLATION_ID}}) == "ignored"

    def test_suspend_unsuspend_and_delete(self, installation, issues):
        process_event(
            "installation", {"action": "suspend", "installation": {"id": INSTALLATION_ID, "suspended_at": None}}
        )
        installation.refresh_from_db()
        assert installation.suspended_at is not None
        # a suspended installation's events are skipped
        assert process_event("create", _payload(ref="PROJ-1", ref_type="branch")) == "suspended"

        process_event("installation", {"action": "unsuspend", "installation": {"id": INSTALLATION_ID}})
        installation.refresh_from_db()
        assert installation.suspended_at is None

        process_event("installation", {"action": "new_permissions_accepted", "installation": {"id": INSTALLATION_ID}})
        assert WorkspaceGitHubInstallation.objects.filter(pk=installation.pk).exists()

        process_event("create", _payload(ref="PROJ-1", ref_type="branch"))
        process_event("installation", {"action": "deleted", "installation": {"id": INSTALLATION_ID}})
        assert not WorkspaceGitHubInstallation.all_objects.filter(pk=installation.pk).exists()
        assert not WorkspaceGitHubRepository.all_objects.exists()
        # development links stay on the work items
        [link] = _links(issues[0], "branch")
        assert link.repository is None and link.repository_full_name == "acme/api"

    def test_repositories_added_and_removed(self, installation):
        process_event(
            "installation_repositories",
            {
                "action": "added",
                "installation": {"id": INSTALLATION_ID, "repository_selection": "all"},
                "repositories_added": [dict(REPO), {"id": 100, "full_name": "acme/web", "private": False}],
                "repositories_removed": [],
            },
        )
        installation.refresh_from_db()
        assert installation.repository_selection == "all"
        assert sorted(installation.repositories.values_list("full_name", flat=True)) == ["acme/api", "acme/web"]

        process_event(
            "installation_repositories",
            {
                "action": "removed",
                "installation": {"id": INSTALLATION_ID, "repository_selection": "selected"},
                "repositories_added": [],
                "repositories_removed": [{"id": 99, "full_name": "acme/api"}],
            },
        )
        installation.refresh_from_db()
        assert installation.repository_selection == "selected"
        assert list(installation.repositories.values_list("full_name", flat=True)) == ["acme/web"]
