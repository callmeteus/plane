# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pure helpers of the Jira plugin: media node → attachment mapping, dev-status parsing, Jira people."""

import pytest

from plane.plugins.jira.adf import adf_to_html, media_nodes
from plane.plugins.jira.development import (
    parse_detail,
    repository_from_item_url,
    repository_from_url,
    wanted_details,
)
from plane.plugins.jira.importer import parse_datetime, person
from plane.plugins.jira.media import map_media, rendered_attachment_ids

pytestmark = pytest.mark.unit


def media(alt=None, media_id="uuid", kind="file"):
    attrs = {"id": media_id, "type": kind, "collection": ""}
    if alt is not None:
        attrs["alt"] = alt
    return {"type": "media", "attrs": attrs}


def doc_with(*nodes):
    return {"type": "doc", "version": 1, "content": [{"type": "mediaSingle", "content": [n]} for n in nodes]}


class TestRenderedIds:
    def test_both_url_forms_in_order(self):
        html = (
            '<p><span class="image-wrap"><a href="/secure/attachment/10010/shot.png">'
            '<img src="/secure/thumbnail/10010/shot.png" alt="shot.png"></a></span></p>'
            '<p><img src="https://acme.atlassian.net/rest/api/3/attachment/content/10012" /></p>'
            "<p><a href='/rest/api/3/attachment/content/10013?x=1&amp;y=2'>spec.pdf</a></p>"
            '<p><a href="https://example.com/secure/attachment">not one</a>'
            '<img src="https://cdn.example.com/x.png"></p>'
        )
        assert rendered_attachment_ids(html) == ["10010", "10012", "10013"]

    def test_none_without_html(self):
        assert rendered_attachment_ids(None) is None
        assert rendered_attachment_ids("") == []


class TestMapMedia:
    files = {"1": "shot.png", "2": "image.png", "3": "image.png", "4": "spec.pdf"}

    def test_positional_order_wins_for_duplicate_names(self):
        nodes = media_nodes(doc_with(media("shot.png"), media("image.png")))
        mapping = map_media(nodes, ["1", "2"], self.files)
        assert [mapping[id(n)] for n in nodes] == ["1", "2"]

    def test_unique_name_without_rendered_html(self):
        nodes = media_nodes(doc_with(media("spec.pdf"), media("shot.png")))
        mapping = map_media(nodes, None, self.files)
        assert [mapping[id(n)] for n in nodes] == ["4", "1"]

    def test_count_mismatch_falls_back_to_names(self):
        nodes = media_nodes(doc_with(media("shot.png"), media("image.png"), media("unknown.png")))
        mapping = map_media(nodes, ["1", "2"], self.files)
        # duplicate name, no usable order: the newest attachment with that name; unknown name: unmapped
        assert mapping[id(nodes[0])] == "1"
        assert mapping[id(nodes[1])] == "3"
        assert id(nodes[2]) not in mapping

    def test_edited_alt_uses_the_rendered_order(self):
        nodes = media_nodes(doc_with(media("my diagram")))
        assert map_media(nodes, ["2"], self.files) == {id(nodes[0]): "2"}

    def test_rendered_id_of_another_issue_is_ignored(self):
        nodes = media_nodes(doc_with(media()))
        assert map_media(nodes, ["999"], self.files) == {}

    def test_media_nodes_skip_external_images_and_keep_document_order(self):
        document = {
            "type": "doc",
            "content": [
                {"type": "paragraph", "content": [{"type": "mediaInline", "attrs": {"id": "a", "type": "file"}}]},
                {"type": "mediaSingle", "content": [media(kind="external")]},
                {"type": "mediaGroup", "content": [media(media_id="b"), media(media_id="c")]},
            ],
        }
        assert [n["attrs"]["id"] for n in media_nodes(document)] == ["a", "b", "c"]

    def test_hook_output_replaces_the_placeholder(self):
        document = doc_with(media("shot.png"), media("other.png"))
        html = adf_to_html(document, lambda node: "<hr>" if node["attrs"]["alt"] == "shot.png" else None)
        assert html == "<hr><p><em>[Attachment: other.png]</em></p>"

    def test_external_image_becomes_a_link(self):
        node = {"type": "media", "attrs": {"type": "external", "url": "https://example.com/a.png"}}
        assert 'href="https://example.com/a.png"' in adf_to_html(doc_with(node))


class TestDevelopment:
    def test_repository_names(self):
        assert repository_from_url("https://github.com/acme/web") == "acme/web"
        assert repository_from_url("https://gitlab.com/group/sub/app.git") == "group/sub/app"
        assert repository_from_url("https://bitbucket.example.com/projects/OPS/repos/infra") == "OPS/infra"
        assert repository_from_url("javascript:alert(1)") == ""
        assert repository_from_item_url("https://github.com/acme/web/pull/12") == "acme/web"
        assert repository_from_item_url("https://github.com/src/web/tree/feature/x") == "src/web"
        assert repository_from_item_url("https://gitlab.com/group/sub/app/-/merge_requests/3") == "group/sub/app"
        assert repository_from_item_url("https://bitbucket.org/team/api/pull-requests/7/overview") == "team/api"

    def test_wanted_details(self):
        summary = {
            "summary": {
                "pullrequest": {
                    "overall": {"count": 3},
                    "byInstanceType": {"GitHub": {"count": 2}, "GitLab": {"count": 1}, "bad type!": {"count": 1}},
                },
                "branch": {"overall": {"count": 0}, "byInstanceType": {"GitHub": {"count": 0}}},
                "repository": {"overall": {"count": 1}, "byInstanceType": {"GitHub": {"count": 1}}},
                "build": {"overall": {"count": 4}, "byInstanceType": {"cloud-providers": {"count": 4}}},
            }
        }
        assert wanted_details(summary) == [
            ("GitHub", "pullrequest"),
            ("GitLab", "pullrequest"),
            ("GitHub", "repository"),
        ]
        assert wanted_details({}) == [] and wanted_details(None) == []

    def test_parse_detail(self):
        body = {
            "errors": [],
            "detail": [
                {
                    "pullRequests": [
                        {
                            "id": "#12",
                            "name": "WEB-1 Login",
                            "url": "https://github.com/acme/web/pull/12",
                            "status": "MERGED",
                            "author": {"name": "octo", "avatar": "https://avatars.example.com/octo"},
                            "lastUpdate": "2026-01-02T10:00:00.000+0000",
                            "source": {"branch": "WEB-1-login"},
                            "destination": {"branch": "main"},
                            "repositoryUrl": "https://github.com/acme/web",
                        },
                        {"id": "#13", "url": "https://github.com/acme/web/pull/13", "status": "OPEN", "draft": True},
                        {"id": "x", "url": "https://github.com/acme/web/pull/14", "status": "DECLINED"},
                    ],
                    "branches": [
                        {
                            "name": "WEB-1-login",
                            "url": "https://github.com/acme/web/tree/WEB-1-login",
                            "repository": {"name": "web", "url": "https://github.com/acme/web"},
                            "lastCommit": {"author": {"name": "octo"}, "authorTimestamp": "2026-01-01T09:00:00Z"},
                        }
                    ],
                    "repositories": [
                        {
                            "name": "acme/web",
                            "url": "https://github.com/acme/web",
                            "commits": [
                                {
                                    "id": "a" * 40,
                                    "displayId": "aaaaaaa",
                                    "message": "WEB-1 first line\n\nbody",
                                    "url": f"https://github.com/acme/web/commit/{'a' * 40}",
                                    "author": {"name": "Octo Cat", "avatar": "javascript:x"},
                                    "authorTimestamp": "2026-01-01T08:00:00.000+0000",
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        links = parse_detail(body, "GitHub", parse_datetime)
        by_id = {(link.kind, link.external_id): link for link in links}
        merged = by_id[("pull_request", "12")]
        assert (merged.repository, merged.state, merged.title, merged.author_login) == (
            "acme/web",
            "merged",
            "WEB-1 Login",
            "octo",
        )
        assert merged.metadata == {"source_branch": "WEB-1-login", "destination_branch": "main"}
        assert merged.occurred_at.isoformat() == "2026-01-02T10:00:00+00:00"
        assert by_id[("pull_request", "13")].state == "draft"
        assert by_id[("pull_request", "14")].state == "closed"
        branch = by_id[("branch", "WEB-1-login")]
        assert (branch.repository, branch.state) == ("acme/web", "active")
        commit = by_id[("commit", "a" * 40)]
        assert (commit.title, commit.author_avatar_url, commit.state) == ("WEB-1 first line", "", "")


class TestPeople:
    def test_person(self):
        human = person(
            {
                "accountId": "a1",
                "emailAddress": "ana@acme.com",
                "displayName": "Ana Lima",
                "accountType": "atlassian",
                "active": True,
                "avatarUrls": {"48x48": "https://avatar.example.com/a1"},
            }
        )
        assert (human.email, human.name, human.avatar_url, human.is_bot, human.is_active) == (
            "ana@acme.com",
            "Ana Lima",
            "https://avatar.example.com/a1",
            False,
            True,
        )
        assert person({"accountId": "b", "accountType": "app"}).is_bot
        assert person({"accountId": "c", "accountType": "customer"}).is_bot
        assert person({"accountId": "d", "active": False}).is_active is False
        assert person(None) is None and person({}) is None
