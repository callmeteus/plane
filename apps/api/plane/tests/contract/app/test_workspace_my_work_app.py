# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the home "My work" widget endpoint.

``GET /api/workspaces/<slug>/my-work/`` lists the requesting user's open work items across every project
they are an active member of: completed/cancelled items, items assigned to someone else and items from
projects the user left are excluded. Results are ordered by priority, then by due date.
"""

from datetime import date

import pytest
from django.urls import reverse
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, Project, ProjectMember, State, User, WorkspaceMember
from plane.db.models.workspace import WorkspaceHomePreference


def _project(workspace, user, identifier, is_active=True, role=20, guest_view_all_features=True):
    project = Project.objects.create(
        name=identifier,
        identifier=identifier,
        workspace=workspace,
        created_by=user,
        guest_view_all_features=guest_view_all_features,
    )
    ProjectMember.objects.update_or_create(
        project=project, member=user, defaults={"workspace": workspace, "role": role, "is_active": is_active}
    )
    return project


def _state(project, group):
    return State.objects.create(name=group.title(), group=group, project=project, workspace=project.workspace)


def _issue(project, state, assignee, name, priority="none", target_date=None, created_by=None):
    issue = Issue.objects.create(
        name=name,
        project=project,
        workspace=project.workspace,
        state=state,
        priority=priority,
        target_date=target_date,
    )
    if created_by:
        # BaseModel.save() overwrites created_by with the request user, so set it afterwards
        Issue.objects.filter(pk=issue.pk).update(created_by=created_by)
    if assignee:
        IssueAssignee.objects.create(issue=issue, assignee=assignee, project=project, workspace=project.workspace)
    return issue


@pytest.mark.contract
class TestMyWorkEndpoint:
    @pytest.mark.django_db
    def test_lists_open_assigned_items_across_projects(self, session_client, create_user, workspace):
        other = User.objects.create(email="other@plane.so", username="other_user")
        WorkspaceMember.objects.create(workspace=workspace, member=other, role=15)

        alpha = _project(workspace, create_user, "ALPHA")
        beta = _project(workspace, create_user, "BETA")
        left = _project(workspace, create_user, "LEFT", is_active=False)

        alpha_started = _state(alpha, "started")
        alpha_done = _state(alpha, "completed")
        beta_backlog = _state(beta, "backlog")
        left_started = _state(left, "started")

        low_soon = _issue(alpha, alpha_started, create_user, "low soon", "low", date(2026, 1, 1))
        urgent = _issue(beta, beta_backlog, create_user, "urgent", "urgent")
        high_late = _issue(alpha, alpha_started, create_user, "high late", "high", date(2026, 3, 1))
        high_early = _issue(beta, beta_backlog, create_user, "high early", "high", date(2026, 2, 1))
        _issue(alpha, alpha_done, create_user, "done")
        _issue(alpha, alpha_started, other, "someone else's")
        _issue(left, left_started, create_user, "from a project I left")

        response = session_client.get(reverse("workspace-my-work", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["total_count"] == 4
        assert [item["id"] for item in response.data["results"]] == [
            urgent.id,
            high_early.id,
            high_late.id,
            low_soon.id,
        ]
        first = response.data["results"][0]
        assert first["project_identifier"] == "BETA"
        assert first["state_group"] == "backlog"

    @pytest.mark.django_db
    def test_restricted_guest_only_sees_items_they_created(self, session_client, create_user, workspace):
        other = User.objects.create(email="other@plane.so", username="other_user")
        restricted = _project(workspace, create_user, "GST", role=5, guest_view_all_features=False)
        state = _state(restricted, "started")

        own = _issue(restricted, state, create_user, "mine", created_by=create_user)
        _issue(restricted, state, create_user, "created by someone else", created_by=other)

        response = session_client.get(reverse("workspace-my-work", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_200_OK
        assert [item["id"] for item in response.data["results"]] == [own.id]
        assert response.data["total_count"] == 1

    @pytest.mark.django_db
    def test_requires_workspace_membership(self, api_client, workspace):
        outsider = User.objects.create(email="outsider@plane.so", username="outsider")
        api_client.force_authenticate(user=outsider)

        response = api_client.get(reverse("workspace-my-work", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestHomePreferenceNewWidgets:
    @pytest.mark.django_db
    def test_new_widget_is_added_above_existing_ones(self, session_client, create_user, workspace):
        for key, sort_order in [("quick_links", 999), ("recents", 998), ("my_stickies", 997)]:
            WorkspaceHomePreference.objects.create(
                workspace=workspace, user=create_user, key=key, sort_order=sort_order
            )

        response = session_client.get(reverse("workspace-home-preference", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_200_OK
        sort_orders = {item["key"]: item["sort_order"] for item in response.data}
        assert sort_orders["my_work"] > sort_orders["quick_links"]

    @pytest.mark.django_db
    def test_first_visit_creates_widgets_in_declared_order(self, session_client, workspace):
        response = session_client.get(reverse("workspace-home-preference", kwargs={"slug": workspace.slug}))

        assert response.status_code == status.HTTP_200_OK
        ordered = [item["key"] for item in sorted(response.data, key=lambda item: -item["sort_order"])]
        assert ordered == ["my_work", "quick_links", "recents", "my_stickies"]
