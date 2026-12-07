# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for workspace permissions restricted to teams.

Admins always hold create_projects / view_analytics / export_data / invite_members and guests never do. Members hold
them by default; once an admin turns ``members_allowed`` off, only members of the granted teams keep them.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Project, Team, TeamMember, User, Workspace, WorkspaceMember

ADMIN, MEMBER, GUEST = 20, 15, 5


def _user(email, workspace, role=MEMBER):
    user = User.objects.create(email=email, username=email.split("@")[0])
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _restrict(session_client, workspace, key, team_ids=()):
    response = session_client.patch(
        f"/api/workspaces/{workspace.slug}/permissions/{key}/",
        {"members_allowed": False, "team_ids": [str(team_id) for team_id in team_ids]},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    return response


def _create_project(client, workspace, identifier):
    return client.post(
        f"/api/workspaces/{workspace.slug}/projects/",
        {"name": f"Project {identifier}", "identifier": identifier},
        format="json",
    )


@pytest.mark.contract
class TestWorkspacePermissionSettings:
    @pytest.mark.django_db
    def test_defaults_allow_every_member(self, session_client, workspace):
        response = session_client.get(f"/api/workspaces/{workspace.slug}/permissions/")

        assert response.status_code == status.HTTP_200_OK
        assert {row["key"]: row["members_allowed"] for row in response.data} == {
            "create_projects": True,
            "view_analytics": True,
            "export_data": True,
            "invite_members": True,
        }

    @pytest.mark.django_db
    def test_only_admins_change_settings(self, workspace):
        member = _user("member@plane.so", workspace)

        response = _client(member).patch(
            f"/api/workspaces/{workspace.slug}/permissions/create_projects/", {"members_allowed": False}, format="json"
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_rejects_unknown_keys_and_foreign_teams(self, session_client, workspace, create_user):
        other_workspace = Workspace.objects.create(name="Other", slug="other-ws", owner=create_user)
        foreign_team = Team.objects.create(name="Foreign", workspace=other_workspace)

        unknown = session_client.patch(
            f"/api/workspaces/{workspace.slug}/permissions/delete_everything/",
            {"members_allowed": False},
            format="json",
        )
        foreign = session_client.patch(
            f"/api/workspaces/{workspace.slug}/permissions/create_projects/",
            {"team_ids": [str(foreign_team.id)]},
            format="json",
        )

        assert unknown.status_code == status.HTTP_400_BAD_REQUEST
        assert foreign.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestWorkspacePermissionEnforcement:
    @pytest.mark.django_db
    def test_restricting_project_creation_to_a_team(self, session_client, workspace):
        insider = _user("insider@plane.so", workspace)
        outsider = _user("outsider@plane.so", workspace)
        team = Team.objects.create(name="PMO", workspace=workspace)
        TeamMember.objects.create(team=team, workspace=workspace, member=insider)

        assert _create_project(_client(outsider), workspace, "DEF").status_code == status.HTTP_201_CREATED

        _restrict(session_client, workspace, "create_projects", team_ids=[team.id])

        assert _create_project(_client(outsider), workspace, "OUT").status_code == status.HTTP_403_FORBIDDEN
        assert not Project.objects.filter(identifier="OUT").exists()
        assert _create_project(_client(insider), workspace, "INS").status_code == status.HTTP_201_CREATED
        assert _create_project(session_client, workspace, "ADM").status_code == status.HTTP_201_CREATED

    @pytest.mark.django_db
    def test_restricting_analytics_and_exports(self, session_client, workspace):
        member = _user("member@plane.so", workspace)
        client = _client(member)
        analytics_url = f"/api/workspaces/{workspace.slug}/advance-analytics/?tab=overview"
        export_url = f"/api/workspaces/{workspace.slug}/export-issues/?per_page=10&cursor=10:0:0"

        assert client.get(analytics_url).status_code == status.HTTP_200_OK
        assert client.get(export_url).status_code == status.HTTP_200_OK

        _restrict(session_client, workspace, "view_analytics")
        _restrict(session_client, workspace, "export_data")

        assert client.get(analytics_url).status_code == status.HTTP_403_FORBIDDEN
        assert client.get(export_url).status_code == status.HTTP_403_FORBIDDEN
        assert session_client.get(analytics_url).status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_restricting_invitations(self, session_client, workspace):
        member = _user("member@plane.so", workspace)
        _restrict(session_client, workspace, "invite_members")

        response = _client(member).post(
            f"/api/workspaces/{workspace.slug}/invitations/",
            {"emails": [{"email": "new@plane.so", "role": GUEST}]},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_me_endpoint_reflects_role_and_teams(self, session_client, workspace):
        insider = _user("insider@plane.so", workspace)
        guest = _user("guest@plane.so", workspace, role=GUEST)
        team = Team.objects.create(name="Analysts", workspace=workspace)
        TeamMember.objects.create(team=team, workspace=workspace, member=insider)
        TeamMember.objects.create(team=team, workspace=workspace, member=guest)
        _restrict(session_client, workspace, "view_analytics", team_ids=[team.id])
        _restrict(session_client, workspace, "export_data")
        url = f"/api/workspaces/{workspace.slug}/permissions/me/"

        admin_permissions = session_client.get(url).data
        insider_permissions = _client(insider).get(url).data
        guest_permissions = _client(guest).get(url).data

        assert all(admin_permissions.values())
        assert insider_permissions == {
            "create_projects": True,
            "view_analytics": True,
            "export_data": False,
            "invite_members": True,
        }
        # guests never hold workspace permissions, even through a granted team
        assert not any(guest_permissions.values())
