# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for grouping the workspace-wide work item list (the "Tasks" view).

``group_by=project_id`` returns one group per project the user belongs to; without ``group_by`` the list stays flat
(the spreadsheet layout of the global views).
"""

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State


def _project(workspace, user, identifier, member=True):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace, created_by=user)
    if member:
        ProjectMember.objects.update_or_create(
            project=project, member=user, defaults={"workspace": workspace, "role": 20, "is_active": True}
        )
    else:
        ProjectMember.objects.filter(project=project, member=user).delete()
    return project


def _issue(project, name):
    state = State.objects.filter(project=project).first() or State.objects.create(
        name="Todo", group="unstarted", project=project, workspace=project.workspace
    )
    return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state)


@pytest.mark.contract
class TestWorkspaceIssuesGroupBy:
    @pytest.mark.django_db
    def test_groups_work_items_by_project(self, session_client, workspace, create_user):
        alpha = _project(workspace, create_user, "ALP")
        beta = _project(workspace, create_user, "BET")
        hidden = _project(workspace, create_user, "HID", member=False)
        a1, a2 = _issue(alpha, "A1"), _issue(alpha, "A2")
        b1 = _issue(beta, "B1")
        _issue(hidden, "H1")

        response = session_client.get(
            f"/api/workspaces/{workspace.slug}/issues/",
            {"group_by": "project_id", "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["grouped_by"] == "project_id"
        groups = response.data["results"]

        def ids(group_id):
            return {str(item["id"]) for item in groups.get(group_id, {}).get("results", [])}

        assert ids(str(alpha.id)) == {str(a1.id), str(a2.id)}
        assert ids(str(beta.id)) == {str(b1.id)}
        # projects the user is not a member of never show up
        assert str(hidden.id) not in groups
        assert response.data["total_count"] == 3

    @pytest.mark.django_db
    def test_without_group_by_the_list_stays_flat(self, session_client, workspace, create_user):
        alpha = _project(workspace, create_user, "ALP")
        a1 = _issue(alpha, "A1")

        response = session_client.get(f"/api/workspaces/{workspace.slug}/issues/", {"per_page": 50, "cursor": "50:0:0"})

        assert response.status_code == status.HTTP_200_OK
        assert response.data["grouped_by"] is None
        assert [str(item["id"]) for item in response.data["results"]] == [str(a1.id)]
