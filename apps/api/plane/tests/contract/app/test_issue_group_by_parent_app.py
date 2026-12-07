# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for grouping the work item list by parent (``group_by=parent_id``).

Each parent of a listed work item gets a group holding its direct children; work items without a parent land in
the ``None`` group.
"""

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Tree", identifier="TRE", workspace=workspace, created_by=create_user)
    ProjectMember.objects.update_or_create(
        project=project, member=create_user, defaults={"workspace": workspace, "role": 20, "is_active": True}
    )
    return project


def _issue(project, name, parent=None):
    state = State.objects.filter(project=project).first() or State.objects.create(
        name="Todo", group="unstarted", project=project, workspace=project.workspace
    )
    return Issue.objects.create(name=name, project=project, workspace=project.workspace, state=state, parent=parent)


@pytest.mark.contract
class TestIssueGroupByParent:
    @pytest.mark.django_db
    def test_groups_work_items_under_their_parent(self, session_client, workspace, project):
        story = _issue(project, "Story")
        task = _issue(project, "Task", parent=story)
        subtask = _issue(project, "Subtask", parent=task)
        loose = _issue(project, "Loose")

        response = session_client.get(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/",
            {"group_by": "parent_id", "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        groups = response.data["results"]

        def ids(group_id):
            return {str(item["id"]) for item in groups[group_id]["results"]}

        assert ids(str(story.id)) == {str(task.id)}
        assert ids(str(task.id)) == {str(subtask.id)}
        assert ids("None") == {str(story.id), str(loose.id)}
        assert groups[str(story.id)]["total_results"] == 1

    @pytest.mark.django_db
    def test_filtering_one_parent_group_for_load_more(self, session_client, workspace, project):
        story = _issue(project, "Story")
        task = _issue(project, "Task", parent=story)
        _issue(project, "Loose")

        response = session_client.get(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/",
            {"parent": str(story.id), "per_page": 50, "cursor": "50:0:0"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert [str(item["id"]) for item in response.data["results"]] == [str(task.id)]
