# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The "Development" panel of a work item: GitHub branches, commits and pull requests mentioning its key."""

# Third Party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, ProjectEntityPermission, allow_permission, issue_hidden_from_guest
from plane.db.models import Issue, IssueDevelopmentLink, WorkspaceGitHubInstallation
from plane.utils.github_development import suggested_branch_name

from .. import BaseAPIView

# Commits are the noisy kind: return the newest ones and the total
MAX_COMMITS = 50


def serialize_development_link(link):
    return {
        "id": str(link.id),
        "kind": link.kind,
        "repository_full_name": link.repository_full_name,
        "external_id": link.external_id,
        "url": link.url,
        "title": link.title,
        "state": link.state,
        "author_login": link.author_login,
        "author_avatar_url": link.author_avatar_url,
        "occurred_at": link.occurred_at,
        "metadata": link.metadata or {},
        "created_at": link.created_at,
        "updated_at": link.updated_at,
    }


class IssueDevelopmentEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id, issue_id):
        # Archived work items keep their development links (Issue.objects, like issue detail)
        issue = (
            Issue.objects.filter(pk=issue_id, workspace__slug=slug, project_id=project_id)
            .select_related("project")
            .first()
        )
        if issue is None:
            return Response({"error": "Issue not found"}, status=status.HTTP_404_NOT_FOUND)
        if issue_hidden_from_guest(request, slug, project_id, issue_id):
            return Response({"error": "You are not allowed to view this issue"}, status=status.HTTP_403_FORBIDDEN)

        links = IssueDevelopmentLink.objects.filter(issue_id=issue.id, project_id=project_id).order_by(
            "-occurred_at", "-created_at"
        )
        branches = [serialize_development_link(link) for link in links.filter(kind=IssueDevelopmentLink.KIND_BRANCH)]
        pull_requests = [
            serialize_development_link(link) for link in links.filter(kind=IssueDevelopmentLink.KIND_PULL_REQUEST)
        ]
        commits_queryset = links.filter(kind=IssueDevelopmentLink.KIND_COMMIT)
        commits = [serialize_development_link(link) for link in commits_queryset[:MAX_COMMITS]]

        return Response(
            {
                "is_connected": WorkspaceGitHubInstallation.objects.filter(workspace_id=issue.workspace_id).exists(),
                "suggested_branch_name": suggested_branch_name(issue),
                "branches": branches,
                "commits": commits,
                "commits_count": commits_queryset.count() if len(commits) >= MAX_COMMITS else len(commits),
                "pull_requests": pull_requests,
            },
            status=status.HTTP_200_OK,
        )
