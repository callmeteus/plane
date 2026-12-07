# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for teams and the project access they grant.

A team's project role is materialized as ``ProjectMember`` rows for its members: joining the team grants access,
leaving it removes access unless the person was also added directly, and the effective role is the highest of the
direct and team roles (capped at guest for workspace guests).
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Project,
    ProjectMember,
    Team,
    TeamMember,
    TeamProjectAccess,
    User,
    Workspace,
    WorkspaceMember,
)

ADMIN, MEMBER, GUEST = 20, 15, 5


def _user(email, workspace, role=MEMBER):
    user = User.objects.create(email=email, username=email.split("@")[0])
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _membership(project, user):
    return ProjectMember.objects.filter(project=project, member=user).first()


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Apollo", identifier="APL", workspace=workspace, created_by=create_user)
    ProjectMember.objects.update_or_create(
        project=project, member=create_user, defaults={"workspace": workspace, "role": ADMIN, "is_active": True}
    )
    return project


def _teams_url(workspace, *parts):
    return "/".join([f"/api/workspaces/{workspace.slug}/teams", *map(str, parts)]) + "/"


def _project_teams_url(workspace, project, *parts):
    return "/".join([f"/api/workspaces/{workspace.slug}/projects/{project.id}/teams", *map(str, parts)]) + "/"


def _create_team(session_client, workspace, name="Design", member_ids=(), lead_ids=()):
    response = session_client.post(
        _teams_url(workspace),
        {"name": name, "member_ids": [str(i) for i in member_ids], "lead_ids": [str(i) for i in lead_ids]},
        format="json",
    )
    assert response.status_code == status.HTTP_201_CREATED, response.data
    return Team.objects.get(pk=response.data["id"])


def _grant(session_client, workspace, project, team, role):
    response = session_client.post(
        _project_teams_url(workspace, project), {"team_id": str(team.id), "role": role}, format="json"
    )
    assert response.status_code == status.HTTP_201_CREATED, response.data
    return TeamProjectAccess.objects.get(pk=response.data["id"])


@pytest.mark.contract
class TestTeamManagement:
    @pytest.mark.django_db
    def test_admin_creates_team_with_members_and_leads(self, session_client, workspace):
        alice = _user("alice@plane.so", workspace)
        bob = _user("bob@plane.so", workspace)

        team = _create_team(session_client, workspace, member_ids=[alice.id, bob.id], lead_ids=[alice.id])

        response = session_client.get(_teams_url(workspace))
        assert response.status_code == status.HTTP_200_OK
        [data] = response.data
        assert data["name"] == "Design"
        assert set(map(str, data["member_ids"])) == {str(alice.id), str(bob.id)}
        assert list(map(str, data["lead_ids"])) == [str(alice.id)]
        assert TeamMember.objects.filter(team=team).count() == 2

    @pytest.mark.django_db
    def test_team_members_must_belong_to_the_workspace(self, session_client, workspace):
        outsider = User.objects.create(email="out@plane.so", username="out")

        response = session_client.post(
            _teams_url(workspace), {"name": "Ops", "member_ids": [str(outsider.id)]}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Team.objects.filter(name="Ops").exists()

    @pytest.mark.django_db
    def test_duplicate_team_name_is_rejected(self, session_client, workspace):
        _create_team(session_client, workspace, name="Design")

        response = session_client.post(_teams_url(workspace), {"name": "design"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_workspace_member_cannot_create_teams(self, workspace):
        member = _user("member@plane.so", workspace)

        response = _client(member).post(_teams_url(workspace), {"name": "Rogue"}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_lead_manages_members_but_plain_member_cannot(self, session_client, workspace):
        lead = _user("lead@plane.so", workspace)
        plain = _user("plain@plane.so", workspace)
        newcomer = _user("new@plane.so", workspace)
        team = _create_team(session_client, workspace, member_ids=[lead.id, plain.id], lead_ids=[lead.id])

        denied = _client(plain).post(
            _teams_url(workspace, team.id, "members"), {"member_ids": [str(newcomer.id)]}, format="json"
        )
        assert denied.status_code == status.HTTP_403_FORBIDDEN

        added = _client(lead).post(
            _teams_url(workspace, team.id, "members"), {"member_ids": [str(newcomer.id)]}, format="json"
        )
        assert added.status_code == status.HTTP_200_OK
        assert TeamMember.objects.filter(team=team, member=newcomer).exists()

        promoted = _client(lead).patch(
            _teams_url(workspace, team.id, "members", newcomer.id), {"is_lead": True}, format="json"
        )
        assert promoted.status_code == status.HTTP_200_OK
        assert TeamMember.objects.get(team=team, member=newcomer).is_lead

        renamed = _client(lead).patch(_teams_url(workspace, team.id), {"name": "Design System"}, format="json")
        assert renamed.status_code == status.HTTP_200_OK
        assert Team.objects.get(pk=team.pk).name == "Design System"

        # deleting a team is reserved to workspace admins
        assert _client(lead).delete(_teams_url(workspace, team.id)).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
class TestTeamProjectAccess:
    @pytest.mark.django_db
    def test_team_access_follows_team_membership(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        bob = _user("bob@plane.so", workspace)
        team = _create_team(session_client, workspace, member_ids=[alice.id])

        _grant(session_client, workspace, project, team, MEMBER)
        alice_row = _membership(project, alice)
        assert alice_row.is_active and alice_row.role == MEMBER and not alice_row.is_direct

        # the member list tells team-only members apart
        listed = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/")
        is_direct = {str(row["member"]): row["is_direct"] for row in listed.data}
        assert is_direct[str(alice.id)] is False

        # joining the team grants access
        session_client.post(_teams_url(workspace, team.id, "members"), {"member_ids": [str(bob.id)]}, format="json")
        assert _membership(project, bob).is_active

        # leaving the team removes it
        response = session_client.delete(_teams_url(workspace, team.id, "members", bob.id))
        assert response.status_code == status.HTTP_200_OK
        assert not _membership(project, bob).is_active
        assert _membership(project, alice).is_active

    @pytest.mark.django_db
    def test_effective_role_is_the_highest_and_direct_access_survives(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        ProjectMember.objects.create(project=project, member=alice, workspace=workspace, role=GUEST)
        team = _create_team(session_client, workspace, member_ids=[alice.id])

        access = _grant(session_client, workspace, project, team, ADMIN)
        row = _membership(project, alice)
        assert row.role == ADMIN and row.is_direct and row.direct_role == GUEST

        # lowering the team role below the direct one falls back to the direct role
        session_client.patch(_project_teams_url(workspace, project, access.id), {"role": GUEST}, format="json")
        assert _membership(project, alice).role == GUEST

        session_client.patch(_project_teams_url(workspace, project, access.id), {"role": MEMBER}, format="json")
        assert _membership(project, alice).role == MEMBER

        # removing the team's access keeps the direct membership with its direct role
        response = session_client.delete(_project_teams_url(workspace, project, access.id))
        assert response.status_code == status.HTTP_204_NO_CONTENT
        row = _membership(project, alice)
        assert row.is_active and row.role == GUEST and row.direct_role is None

    @pytest.mark.django_db
    def test_workspace_guests_are_capped_at_project_guest(self, session_client, workspace, project):
        guest = _user("guest@plane.so", workspace, role=GUEST)
        team = _create_team(session_client, workspace, member_ids=[guest.id])

        _grant(session_client, workspace, project, team, ADMIN)

        assert _membership(project, guest).role == GUEST

    @pytest.mark.django_db
    def test_deleting_a_team_removes_its_access(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        team = _create_team(session_client, workspace, member_ids=[alice.id])
        _grant(session_client, workspace, project, team, MEMBER)

        response = session_client.delete(_teams_url(workspace, team.id))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not _membership(project, alice).is_active
        assert not TeamProjectAccess.objects.filter(team=team).exists()

    @pytest.mark.django_db
    def test_only_project_admins_grant_team_access(self, session_client, workspace, project):
        member = _user("member@plane.so", workspace)
        ProjectMember.objects.create(project=project, member=member, workspace=workspace, role=MEMBER)
        team = _create_team(session_client, workspace)

        response = _client(member).post(
            _project_teams_url(workspace, project), {"team_id": str(team.id), "role": MEMBER}, format="json"
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.django_db
    def test_invalid_role_is_rejected(self, session_client, workspace, project):
        team = _create_team(session_client, workspace)

        response = session_client.post(
            _project_teams_url(workspace, project), {"team_id": str(team.id), "role": 99}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.contract
class TestDirectMembershipWithTeams:
    @pytest.mark.django_db
    def test_team_member_cannot_be_removed_directly_or_leave(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        team = _create_team(session_client, workspace, member_ids=[alice.id])
        _grant(session_client, workspace, project, team, MEMBER)
        row = _membership(project, alice)

        removed = session_client.delete(f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/{row.id}/")
        assert removed.status_code == status.HTTP_400_BAD_REQUEST

        left = _client(alice).post(f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/leave/")
        assert left.status_code == status.HTTP_400_BAD_REQUEST
        assert _membership(project, alice).is_active

    @pytest.mark.django_db
    def test_direct_role_change_keeps_higher_team_role(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        row = ProjectMember.objects.create(project=project, member=alice, workspace=workspace, role=GUEST)
        team = _create_team(session_client, workspace, member_ids=[alice.id])
        access = _grant(session_client, workspace, project, team, MEMBER)

        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/members/{row.id}/",
            {"role": ADMIN, "is_direct": False},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        row = _membership(project, alice)
        assert row.role == ADMIN and row.is_direct

        # with the team gone, the new direct role remains
        session_client.delete(_project_teams_url(workspace, project, access.id))
        row = _membership(project, alice)
        assert row.is_active and row.role == ADMIN

    @pytest.mark.django_db
    def test_removing_from_workspace_drops_team_memberships(self, session_client, workspace, project):
        alice = _user("alice@plane.so", workspace)
        team = _create_team(session_client, workspace, member_ids=[alice.id])
        _grant(session_client, workspace, project, team, MEMBER)
        workspace_member = WorkspaceMember.objects.get(workspace=workspace, member=alice)

        response = session_client.delete(f"/api/workspaces/{workspace.slug}/members/{workspace_member.id}/")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not TeamMember.objects.filter(team=team, member=alice).exists()
        assert not _membership(project, alice).is_active

    @pytest.mark.django_db
    def test_upgrading_a_workspace_guest_applies_the_full_team_role(self, session_client, workspace, project):
        guest = _user("guest@plane.so", workspace, role=GUEST)
        team = _create_team(session_client, workspace, member_ids=[guest.id])
        _grant(session_client, workspace, project, team, ADMIN)
        workspace_member = WorkspaceMember.objects.get(workspace=workspace, member=guest)

        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/members/{workspace_member.id}/", {"role": MEMBER}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert _membership(project, guest).role == ADMIN

    @pytest.mark.django_db
    def test_workspace_role_change_only_touches_that_workspace(self, session_client, workspace, project):
        guest = _user("guest@plane.so", workspace, role=GUEST)
        other_workspace = Workspace.objects.create(name="Other", slug="other-ws", owner=guest)
        WorkspaceMember.objects.create(workspace=other_workspace, member=guest, role=ADMIN)
        other_project = Project.objects.create(name="Other", identifier="OTH", workspace=other_workspace)
        other_team = Team.objects.create(name="Other team", workspace=other_workspace)
        TeamMember.objects.create(team=other_team, workspace=other_workspace, member=guest)
        TeamProjectAccess.objects.create(team=other_team, project=other_project, role=MEMBER)
        workspace_member = WorkspaceMember.objects.get(workspace=workspace, member=guest)

        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/members/{workspace_member.id}/", {"role": MEMBER}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert not ProjectMember.objects.filter(project=other_project, member=guest).exists()
