# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the project Backlog.

The backlog is the work items whose state is in the ``backlog`` group. Projects turn it on with ``backlog_view``
(on by default); the web app then lists the backlog on its own page and leaves it out of the work items list,
splitting the list endpoint with ``exclude_state_group``.
"""

import json

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State

NON_BACKLOG_GROUPS = "unstarted,started,completed,cancelled"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Planner", identifier="PLN", workspace=workspace, created_by=create_user)
    ProjectMember.objects.update_or_create(
        project=project, member=create_user, defaults={"workspace": workspace, "role": 20, "is_active": True}
    )
    return project


@pytest.fixture
def states(project):
    def state(name, group, sequence):
        return State.objects.create(
            name=name, group=group, sequence=sequence, project=project, workspace=project.workspace
        )

    return {
        "backlog": state("Backlog", "backlog", 1000),
        "ideas": state("Ideas", "backlog", 2000),
        "todo": state("Todo", "unstarted", 3000),
        "doing": state("In Progress", "started", 4000),
        "done": state("Done", "completed", 5000),
    }


@pytest.fixture
def issues(project, states):
    def issue(name, state, priority="none"):
        return Issue.objects.create(
            name=name, project=project, workspace=project.workspace, state=state, priority=priority
        )

    return {
        "idea": issue("Idea", states["backlog"], "high"),
        "request": issue("Request", states["ideas"]),
        "todo": issue("Todo", states["todo"], "high"),
        "doing": issue("Doing", states["doing"]),
        "done": issue("Done", states["done"]),
    }


def _list_url(workspace, project):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/"


def _ids(results):
    return {str(item["id"]) for item in results}


@pytest.mark.contract
class TestProjectBacklogViewField:
    @pytest.mark.django_db
    def test_new_projects_have_the_backlog_view_on(self, session_client, workspace):
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/", {"name": "Fresh", "identifier": "FRS"}, format="json"
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["backlog_view"] is True
        assert Project.objects.get(identifier="FRS", workspace=workspace).backlog_view is True

    @pytest.mark.django_db
    def test_project_list_and_detail_return_the_backlog_view(self, session_client, workspace, project):
        listed = session_client.get(f"/api/workspaces/{workspace.slug}/projects/")
        detail = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/")

        assert listed.status_code == status.HTTP_200_OK
        assert listed.json()[0]["backlog_view"] is True
        assert detail.status_code == status.HTTP_200_OK
        assert detail.json()["backlog_view"] is True

    @pytest.mark.django_db
    def test_admin_turns_the_backlog_view_off_and_on(self, session_client, workspace, project):
        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/"

        response = session_client.patch(url, {"backlog_view": False}, format="json")
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert project.backlog_view is False

        response = session_client.patch(url, {"backlog_view": True}, format="json")
        assert response.status_code == status.HTTP_200_OK
        project.refresh_from_db()
        assert project.backlog_view is True


@pytest.mark.contract
class TestProjectIssueListExcludeStateGroup:
    @pytest.mark.django_db
    def test_work_items_list_leaves_the_backlog_out(self, session_client, workspace, project, issues):
        response = session_client.get(
            _list_url(workspace, project), {"exclude_state_group": "backlog", "per_page": 50, "cursor": "50:0:0"}
        )

        assert response.status_code == status.HTTP_200_OK
        assert _ids(response.data["results"]) == {
            str(issues["todo"].id),
            str(issues["doing"].id),
            str(issues["done"].id),
        }
        assert response.data["total_count"] == 3

    @pytest.mark.django_db
    def test_backlog_page_lists_only_the_backlog(self, session_client, workspace, project, issues):
        response = session_client.get(
            _list_url(workspace, project),
            {"exclude_state_group": NON_BACKLOG_GROUPS, "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert _ids(response.data["results"]) == {str(issues["idea"].id), str(issues["request"].id)}
        assert response.data["total_count"] == 2

    @pytest.mark.django_db
    def test_without_the_param_everything_is_listed(self, session_client, workspace, project, issues):
        response = session_client.get(_list_url(workspace, project), {"per_page": 50, "cursor": "50:0:0"})

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total_count"] == 5

    @pytest.mark.django_db
    def test_grouped_counts_leave_the_backlog_out(self, session_client, workspace, project, states, issues):
        response = session_client.get(
            _list_url(workspace, project),
            {"exclude_state_group": "backlog", "group_by": "state_id", "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        groups = response.data["results"]
        assert response.data["total_count"] == 3
        assert groups[str(states["backlog"].id)]["total_results"] == 0
        assert groups[str(states["ideas"].id)]["total_results"] == 0
        assert groups[str(states["todo"].id)]["total_results"] == 1
        assert _ids(groups[str(states["todo"].id)]["results"]) == {str(issues["todo"].id)}

    @pytest.mark.django_db
    def test_load_more_of_an_out_of_scope_group_stays_empty(self, session_client, workspace, project, issues):
        # "load more" on a state group column adds `state_group=<group>`; the exclusion must still win
        response = session_client.get(
            _list_url(workspace, project),
            {"exclude_state_group": NON_BACKLOG_GROUPS, "state_group": "started", "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data["results"] == []
        assert response.data["total_count"] == 0

    @pytest.mark.django_db
    def test_combines_with_rich_filters(self, session_client, workspace, project, issues):
        response = session_client.get(
            _list_url(workspace, project),
            {
                "exclude_state_group": NON_BACKLOG_GROUPS,
                "filters": json.dumps({"priority__in": "high"}),
                "per_page": 50,
                "cursor": "50:0:0",
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert _ids(response.data["results"]) == {str(issues["idea"].id)}
