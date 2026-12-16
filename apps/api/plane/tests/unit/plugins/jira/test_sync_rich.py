# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Jira import through ``sync_link``: inline images, development links and members (no network)."""

import re

import pytest

from plane.db.models import (
    FileAsset,
    InstancePlugin,
    IssueAssignee,
    IssueComment,
    IssueDevelopmentLink,
    Profile,
    ProjectMember,
    PluginSyncRun,
    User,
    WorkspaceGitHubInstallation,
    WorkspaceGitHubRepository,
    WorkspaceMember,
)
from plane.tests.automation_helpers import ADMIN, GUEST, add_member, make_user

from .fake import doc
from .test_sync import env, issue_for, jira, run, set_settings  # noqa: F401 - fixtures and helpers

pytestmark = [pytest.mark.unit, pytest.mark.django_db]

MB = 1024 * 1024
SRC_RE = re.compile(r'<image-component src="([0-9a-f-]{36})"')


def single(media_attrs):
    return {"type": "mediaSingle", "attrs": {"layout": "center"}, "content": [{"type": "media", "attrs": media_attrs}]}


def image(alt, **extra):
    return single({"id": f"uuid-{alt}", "type": "file", "collection": "", "alt": alt, **extra})


def img(attachment_id):
    return f'<p><span class="image-wrap"><img src="/rest/api/3/attachment/content/{attachment_id}" /></span></p>'


def attachment(attachment_id, filename, size=4, mime="image/png"):
    return {"id": attachment_id, "filename": filename, "size": size, "mimeType": mime}


def add_design_issue(fake):
    fake.files.update({"9101": b"PNG1", "9102": b"PNG2", "9103": b"PNG3", "9106": b"<svg/>"})
    comment = {
        "id": "7001",
        "author": {"displayName": "Alice", "emailAddress": "alice@acme.com"},
        "body": {
            "type": "doc",
            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "See"}]}] + [image("image.png")],
        },
    }
    fake.add(
        "104",
        "WEB-104",
        "Design",
        description={
            "type": "doc",
            "version": 1,
            "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": "Before"}]},
                image("shot.png", width=1280, height=720),
                image("image.png"),
                image("big.png"),
                image("missing.png"),
                image("diagram.svg"),
                image("nowhere.png"),
            ],
        },
        attachment=[
            attachment("9101", "shot.png"),
            attachment("9102", "image.png"),
            attachment("9103", "image.png"),
            attachment("9104", "big.png", size=2 * MB),
            attachment("9105", "missing.png"),
            attachment("9106", "diagram.svg", size=6, mime="image/svg+xml"),
        ],
        comment={"comments": [comment], "total": 1},
    )
    # the rendered description lists the files in document order; "nowhere.png" is a file of another issue
    fake.rendered["104"] = {
        "description": "<p>Before</p>" + "".join(img(i) for i in ("9101", "9102", "9104", "9105", "9106", "777")),
        "comment": {"comments": [{"id": "7001", "body": "<p>See</p>" + img("9103")}]},
    }


@pytest.fixture
def small_limit(env):  # noqa: F811
    InstancePlugin.objects.filter(plugin_id="jira").update(settings={"max_attachment_size_mb": 1})


# --------------------------------------------------------------------------------------------------------------
# Inline images
# --------------------------------------------------------------------------------------------------------------


def test_inline_images_in_descriptions_and_comments(env, small_limit):  # noqa: F811
    fake = env["jira"]
    add_design_issue(fake)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)
    # rendered fields are asked for with full reads
    assert any(b.get("expand") == ["renderedFields"] for b in fake.bulk_bodies)

    issue = issue_for(env, "104")
    html = issue.description_html
    described = {
        a.external_id: a
        for a in FileAsset.objects.filter(issue=issue, entity_type=FileAsset.EntityTypeContext.ISSUE_DESCRIPTION)
    }
    assert set(described) == {"9101", "9102"}
    assert all(a.is_uploaded and a.project_id == env["project"].id for a in described.values())
    # in document order; the duplicate name "image.png" is resolved by the rendered order (9102, not the newest)
    assert SRC_RE.findall(html) == [str(described["9101"].id), str(described["9102"].id)]
    assert 'width="640px" height="360px"' in html
    assert "[Image: big.png]" in html and "[Image: missing.png]" in html and "[Image: diagram.svg]" in html
    assert "[Attachment: nowhere.png]" in html
    assert "plane-import-image" not in html
    assert any("big.png is larger than 1 MB" in w for w in result.warnings)
    assert any("missing.png could not be downloaded" in w for w in result.warnings)

    comment = IssueComment.objects.get(issue=issue, external_id="7001")
    comment_asset = FileAsset.objects.get(entity_type=FileAsset.EntityTypeContext.COMMENT_DESCRIPTION)
    assert comment_asset.comment_id == comment.id and comment_asset.external_id == "9103"
    assert SRC_RE.findall(comment.comment_html) == [str(comment_asset.id)]

    # they stay attachments too; each file is downloaded once
    attached = set(
        FileAsset.objects.filter(issue=issue, entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT).values_list(
            "external_id", flat=True
        )
    )
    assert attached == {"9101", "9102", "9103", "9106"}
    for attachment_id in ("9101", "9102", "9103"):
        assert fake.count(f"/attachment/content/{attachment_id}") == 1
    assert fake.count("/attachment/content/9104") == 0
    assert result.details["inline_images_created"] == 3

    # a change in Jira: the same assets are reused, nothing is uploaded again
    fake.touch("104", summary="Design v2")
    uploads = FileAsset.objects.count()
    again = run(env["link"])
    assert again.updated_count == 1
    issue.refresh_from_db()
    assert issue.name == "Design v2" and SRC_RE.findall(issue.description_html) == SRC_RE.findall(html)
    assert FileAsset.objects.count() == uploads and again.storage.upload_file.call_count == 0


def test_images_without_rendered_fields_use_file_names(env):  # noqa: F811
    fake = env["jira"]
    add_design_issue(fake)
    del fake.rendered["104"]
    run(env["link"])
    html = issue_for(env, "104").description_html
    by_id = {
        a.external_id: str(a.id)
        for a in FileAsset.objects.filter(entity_type=FileAsset.EntityTypeContext.ISSUE_DESCRIPTION)
    }
    # unique name → that file; duplicate name → the newest file with it (9103)
    assert SRC_RE.findall(html)[:2] == [by_id["9101"], by_id["9103"]]


def test_inline_images_follow_the_attachment_option(env):  # noqa: F811
    fake = env["jira"]
    add_design_issue(fake)
    InstancePlugin.objects.filter(plugin_id="jira").update(settings={"import_attachments": False})
    run(env["link"])
    html = issue_for(env, "104").description_html
    assert "<image-component" not in html and "[Image: shot.png]" in html
    assert not FileAsset.objects.exists()
    assert fake.count("/attachment/content/") == 0


# --------------------------------------------------------------------------------------------------------------
# Development
# --------------------------------------------------------------------------------------------------------------


def pull_request(number, status, title="", **extra):
    return {
        "id": f"#{number}",
        "name": title or f"WEB-101 change {number}",
        "url": f"https://github.com/acme/web/pull/{number}",
        "status": status,
        "author": {"name": "octo", "avatar": "https://avatars.example.com/octo"},
        "lastUpdate": "2026-01-02T10:00:00.000+0000",
        "repositoryName": "acme/web",
        "repositoryUrl": "https://github.com/acme/web",
        **extra,
    }


def set_development(fake, github_prs):
    fake.dev["101"] = {
        "summary": {
            "pullrequest": {
                "overall": {"count": len(github_prs) + 1},
                "byInstanceType": {"GitHub": {"count": len(github_prs)}, "GitLab": {"count": 1}},
            },
            "branch": {"overall": {"count": 1}, "byInstanceType": {"GitHub": {"count": 1}}},
            "repository": {"overall": {"count": 1}, "byInstanceType": {"GitHub": {"count": 1}}},
        },
        "detail": {
            ("GitHub", "pullrequest"): {"errors": [], "detail": [{"pullRequests": github_prs}]},
            ("GitLab", "pullrequest"): {
                "errors": [],
                "detail": [
                    {
                        "pullRequests": [
                            {
                                "id": "!3",
                                "name": "WEB-101 mobile",
                                "url": "https://gitlab.com/group/sub/app/-/merge_requests/3",
                                "status": "OPEN",
                            }
                        ]
                    }
                ],
            },
            ("GitHub", "branch"): {
                "errors": [],
                "detail": [
                    {
                        "branches": [
                            {
                                "name": "WEB-101-card",
                                "url": "https://github.com/acme/web/tree/WEB-101-card",
                                "repository": {"name": "acme/web", "url": "https://github.com/acme/web"},
                            }
                        ]
                    }
                ],
            },
            ("GitHub", "repository"): {
                "errors": [],
                "detail": [
                    {
                        "repositories": [
                            {
                                "name": "acme/web",
                                "url": "https://github.com/acme/web",
                                "commits": [
                                    {
                                        "id": "b" * 40,
                                        "message": "WEB-101 add card form",
                                        "url": f"https://github.com/acme/web/commit/{'b' * 40}",
                                        "author": {"name": "octo"},
                                        "authorTimestamp": "2026-01-01T08:00:00.000+0000",
                                    }
                                ],
                            }
                        ]
                    }
                ],
            },
        },
    }


def links_of(issue):
    return {(link.kind, link.repository_full_name, link.external_id): link for link in issue.development_links.all()}


def test_development_links(env):  # noqa: F811
    fake = env["jira"]
    set_development(
        fake, [pull_request(12, "MERGED"), pull_request(13, "OPEN", draft=True), pull_request(14, "DECLINED")]
    )
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)
    story = issue_for(env, "101")
    links = links_of(story)
    assert set(links) == {
        ("pull_request", "acme/web", "12"),
        ("pull_request", "acme/web", "13"),
        ("pull_request", "acme/web", "14"),
        ("pull_request", "group/sub/app", "3"),
        ("branch", "acme/web", "WEB-101-card"),
        ("commit", "acme/web", "b" * 40),
    }
    states = {key[2]: link.state for key, link in links.items() if key[0] == "pull_request"}
    assert states == {"12": "merged", "13": "draft", "14": "closed", "3": "open"}
    merged = links[("pull_request", "acme/web", "12")]
    assert merged.url == "https://github.com/acme/web/pull/12" and merged.author_login == "octo"
    assert merged.metadata["source"] == "jira" and merged.metadata["provider"] == "GitHub"
    assert merged.occurred_at is not None and merged.project_id == env["project"].id
    assert links[("branch", "acme/web", "WEB-101-card")].state == "active"
    assert links[("commit", "acme/web", "b" * 40)].title == "WEB-101 add card form"
    assert result.details["development_links_created"] == 6
    # only the data types and code hosts the summary counts are read
    assert fake.count("/dev-status/latest/issue/detail") == 4
    # the API of the Development panel returns them (no GitHub installation needed)
    from plane.app.views.issue.development import serialize_development_link

    assert serialize_development_link(merged)["state"] == "merged"

    # re-import: nothing duplicated; a pull request gone from Jira is removed
    set_development(fake, [pull_request(12, "MERGED"), pull_request(13, "OPEN")])
    fake.touch("101", summary="Pay with card v2")
    again = run(env["link"])
    links = links_of(story)
    assert len(links) == 5 and ("pull_request", "acme/web", "14") not in links
    assert links[("pull_request", "acme/web", "13")].state == "open"
    assert again.details["development_links_removed"] == 1
    assert IssueDevelopmentLink.objects.filter(issue=story).count() == 5


def test_development_coexists_with_github_links(env):  # noqa: F811
    fake = env["jira"]
    set_development(fake, [pull_request(13, "OPEN")])
    run(env["link"])
    story = issue_for(env, "101")
    installation = WorkspaceGitHubInstallation.objects.create(
        workspace=env["workspace"], installation_id=1, account_login="acme"
    )
    repository = WorkspaceGitHubRepository.objects.create(
        installation=installation, repository_id=7, full_name="acme/web", html_url="https://github.com/acme/web"
    )
    github = IssueDevelopmentLink.objects.create(
        issue=story,
        project=env["project"],
        workspace=env["workspace"],
        kind="pull_request",
        repository=repository,
        repository_full_name="acme/web",
        external_id="12",
        title="From GitHub",
        state="open",
        metadata={"author_id": 1},
    )

    set_development(fake, [pull_request(12, "MERGED", title="From Jira"), pull_request(13, "OPEN")])
    fake.touch("101", summary="v2")
    run(env["link"])
    github.refresh_from_db()
    assert IssueDevelopmentLink.objects.filter(issue=story, kind="pull_request", external_id="12").count() == 1
    # the GitHub integration's data wins; Jira only fills the blanks
    assert (github.title, github.state) == ("From GitHub", "open")
    assert github.url == "https://github.com/acme/web/pull/12" and github.author_login == "octo"
    assert github.metadata == {"author_id": 1, "also_in": ["jira"]}

    # gone from Jira: the GitHub link stays
    set_development(fake, [pull_request(13, "OPEN")])
    fake.touch("101", summary="v3")
    run(env["link"])
    assert IssueDevelopmentLink.objects.filter(pk=github.pk).exists()


def test_development_unavailable_is_a_warning(env):  # noqa: F811
    fake = env["jira"]
    fake.dev_status = 404
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, result.errors
    assert result.created_count == 5
    assert [w for w in result.warnings if "could not be read from Jira" in w] == [
        "Pull requests, branches and commits could not be read from Jira (The service answered HTTP 404.); "
        "they are not imported in this run."
    ]
    # not asked again for the other issues of the run
    assert fake.count("/dev-status/") == 1

    fake.dev_status = 403
    fake.touch("101", summary="v2")
    second = run(env["link"])
    assert second.status == PluginSyncRun.STATUS_SUCCESS, second.errors


def test_development_partial_answer_keeps_the_links(env):  # noqa: F811
    fake = env["jira"]
    set_development(fake, [pull_request(12, "OPEN")])
    run(env["link"])
    story = issue_for(env, "101")
    fake.dev["101"]["detail"][("GitLab", "pullrequest")] = {
        "errors": [{"error": "GitLab did not answer"}],
        "detail": [],
    }
    fake.touch("101", summary="v2")
    result = run(env["link"])
    assert any("WEB-101: some pull requests" in w and "GitLab did not answer" in w for w in result.warnings)
    assert ("pull_request", "group/sub/app", "3") in links_of(story)


def test_development_option_off(env):  # noqa: F811
    fake = env["jira"]
    set_development(fake, [pull_request(12, "OPEN")])
    set_settings(env["link"], import_development=False)
    run(env["link"])
    assert fake.count("/dev-status/") == 0
    assert not IssueDevelopmentLink.objects.exists()


# --------------------------------------------------------------------------------------------------------------
# Members
# --------------------------------------------------------------------------------------------------------------


def jira_user(name, email=None, **extra):
    data = {"accountId": name.lower(), "displayName": name, "accountType": "atlassian", "active": True}
    if email:
        data["emailAddress"] = email
    data["avatarUrls"] = {"48x48": f"https://avatar.example.com/{name.lower()}"}
    data.update(extra)
    return data


def add_people_issue(env):  # noqa: F811
    fake = env["jira"]
    workspace, project = env["workspace"], env["project"]
    carol = make_user(workspace, email="carol@acme.com")
    erin = make_user(workspace, email="erin@acme.com", role=GUEST)
    frank = make_user(workspace, email="frank@acme.com")
    WorkspaceMember.objects.filter(member=frank).update(is_active=False)
    dan = User.objects.create(email="dan@acme.com", username="dan")
    ProjectMember.objects.filter(project=project, member=env["alice"]).update(role=ADMIN)
    authors = [
        jira_user("Erin", "erin@acme.com"),
        jira_user("Frank", "frank@acme.com"),
        jira_user("Automation", "automation@acme.com", accountType="app"),
        jira_user("Gina", "gina@acme.com", active=False),
        jira_user("Robot", "noreply@acme.com"),
        jira_user("Hidden"),
        jira_user("Dan", "DAN@acme.com"),
        jira_user("Alice", "alice@acme.com"),
    ]
    fake.add(
        "105",
        "WEB-105",
        "People",
        assignee=jira_user("Bob Stone", "bob@acme.com"),
        reporter=jira_user("Carol", "carol@acme.com"),
        comment={
            "comments": [{"id": f"80{n}", "author": a, "body": doc("hi")} for n, a in enumerate(authors)],
            "total": len(authors),
        },
    )
    return {"carol": carol, "erin": erin, "frank": frank, "dan": dan}


def role_in_project(project, email):
    row = ProjectMember.objects.filter(project=project, member__email=email, is_active=True).first()
    return row.role if row else None


def test_members_are_created(env):  # noqa: F811
    people = add_people_issue(env)
    workspace, project = env["workspace"], env["project"]
    set_settings(env["link"], create_members=True)
    result = run(env["link"])
    assert result.status == PluginSyncRun.STATUS_SUCCESS, (result.errors, result.warnings)

    bob = User.objects.get(email="bob@acme.com")
    assert bob.is_password_autoset and not bob.is_bot and bob.is_active
    assert (bob.display_name, bob.first_name, bob.last_name) == ("Bob Stone", "Bob", "Stone")
    assert bob.avatar == "https://avatar.example.com/bob stone"
    assert Profile.objects.filter(user=bob).exists()
    assert WorkspaceMember.objects.get(workspace=workspace, member=bob).role == 15
    assert role_in_project(project, "bob@acme.com") == 15
    # the work item is assigned to the new member
    assert list(IssueAssignee.objects.filter(issue=issue_for(env, "105")).values_list("assignee_id", flat=True)) == [
        bob.id
    ]

    # existing users: added to the project (a workspace guest stays a guest); never duplicated or downgraded
    assert role_in_project(project, "carol@acme.com") == 15
    assert role_in_project(project, "erin@acme.com") == 5
    assert WorkspaceMember.objects.get(member=people["erin"]).role == 5
    assert User.objects.filter(email="dan@acme.com").count() == 1
    assert WorkspaceMember.objects.get(workspace=workspace, member=people["dan"]).role == 15
    assert role_in_project(project, "alice@acme.com") == ADMIN
    # a deactivated membership is not reactivated
    assert not WorkspaceMember.objects.get(member=people["frank"]).is_active
    assert role_in_project(project, "frank@acme.com") is None
    assert any("frank@acme.com" in w and "deactivated" in w for w in result.warnings)
    # apps, inactive Jira users, no-reply and hidden emails are skipped
    for email in ("automation@acme.com", "gina@acme.com", "noreply@acme.com"):
        assert not User.objects.filter(email=email).exists()

    assert result.details["users_created"] == 1
    assert result.details["workspace_members_added"] == 2
    assert result.details["project_members_added"] == 4
    assert any("Added 2 people from Jira to the workspace" in w for w in result.warnings)

    # the next run adds nobody
    env["jira"].touch("105", summary="People v2")
    again = run(env["link"])
    assert "users_created" not in again.details and "project_members_added" not in again.details


def test_members_option_off(env):  # noqa: F811
    add_people_issue(env)
    result = run(env["link"])
    assert not User.objects.filter(email="bob@acme.com").exists()
    assert role_in_project(env["project"], "carol@acme.com") is None
    assert any("bob@acme.com is not a member" in w for w in result.warnings)
    assert not IssueAssignee.objects.filter(issue=issue_for(env, "105")).exists()


def test_members_need_a_stored_true(env):  # noqa: F811
    # a stored true is required: the schema default alone does not turn it on
    add_people_issue(env)
    set_settings(env["link"], create_members=None)
    run(env["link"])
    assert not User.objects.filter(email="bob@acme.com").exists()


def test_add_member_helper_keeps_project_admin(env):  # noqa: F811
    # sanity: a member already in the project is not touched by a later run either
    add_member(env["project"], make_user(env["workspace"], email="zoe@acme.com"), role=ADMIN)
    env["jira"].touch("101", assignee=jira_user("Zoe", "zoe@acme.com"))
    set_settings(env["link"], create_members=True)
    run(env["link"])
    assert role_in_project(env["project"], "zoe@acme.com") == ADMIN
