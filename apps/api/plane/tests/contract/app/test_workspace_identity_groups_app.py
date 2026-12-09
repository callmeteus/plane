# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the identity provider groups linked to a workspace.

Only workspace admins see and manage the links (group name + workspace role); members and guests get 403.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import User, Workspace, WorkspaceIdentityGroup, WorkspaceMember, WorkspaceMemberInvite

ADMIN, MEMBER, GUEST = 20, 15, 5


def _user(email, workspace, role=MEMBER):
    user = User.objects.create(email=email, username=email.split("@")[0])
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _url(workspace, pk=None):
    base = f"/api/workspaces/{workspace.slug}/identity-groups/"
    return f"{base}{pk}/" if pk else base


@pytest.mark.contract
class TestWorkspaceIdentityGroups:
    @pytest.mark.django_db
    def test_admin_can_create_list_update_and_delete(self, session_client, workspace):
        response = session_client.post(
            _url(workspace), {"group_name": "  Even7 - Dev  ", "role": MEMBER}, format="json"
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert response.data["group_name"] == "Even7 - Dev"
        assert response.data["role"] == MEMBER
        group_id = response.data["id"]

        response = session_client.get(_url(workspace))
        assert response.status_code == status.HTTP_200_OK
        assert [(row["group_name"], row["role"]) for row in response.data] == [("Even7 - Dev", MEMBER)]

        response = session_client.patch(_url(workspace, group_id), {"role": ADMIN}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert WorkspaceIdentityGroup.objects.get(pk=group_id).role == ADMIN

        response = session_client.delete(_url(workspace, group_id))
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not WorkspaceIdentityGroup.objects.filter(pk=group_id).exists()

        # the same group can be linked again once the link was removed
        response = session_client.post(_url(workspace), {"group_name": "Even7 - Dev", "role": GUEST}, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "payload",
        [
            {"group_name": "   ", "role": MEMBER},
            {"group_name": "", "role": MEMBER},
            {"role": MEMBER},
            {"group_name": "Even7 - Dev", "role": 10},
            {"group_name": "Even7 - Dev", "role": "admin"},
        ],
    )
    def test_invalid_payload_is_rejected(self, session_client, workspace, payload):
        response = session_client.post(_url(workspace), payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not WorkspaceIdentityGroup.objects.exists()

    @pytest.mark.django_db
    def test_duplicate_group_is_rejected(self, session_client, workspace):
        WorkspaceIdentityGroup.objects.create(workspace=workspace, group_name="Even7 - Dev", role=MEMBER)
        response = session_client.post(_url(workspace), {"group_name": "Even7 - Dev", "role": ADMIN}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert WorkspaceIdentityGroup.objects.count() == 1

    @pytest.mark.django_db
    def test_invalid_role_update_is_rejected(self, session_client, workspace):
        group = WorkspaceIdentityGroup.objects.create(workspace=workspace, group_name="Even7 - Dev", role=MEMBER)
        response = session_client.patch(_url(workspace, group.id), {"role": 99}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        group.refresh_from_db()
        assert group.role == MEMBER

    @pytest.mark.django_db
    @pytest.mark.parametrize("role", [MEMBER, GUEST])
    def test_non_admins_get_403(self, workspace, role):
        group = WorkspaceIdentityGroup.objects.create(workspace=workspace, group_name="Even7 - Dev", role=MEMBER)
        client = _client(_user(f"user{role}@example.com", workspace, role=role))

        assert client.get(_url(workspace)).status_code == status.HTTP_403_FORBIDDEN
        response = client.post(_url(workspace), {"group_name": "Even7 - SRE", "role": ADMIN}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert client.patch(_url(workspace, group.id), {"role": ADMIN}, format="json").status_code == 403
        assert client.delete(_url(workspace, group.id)).status_code == status.HTTP_403_FORBIDDEN
        group.refresh_from_db()
        assert group.role == MEMBER
        assert WorkspaceIdentityGroup.objects.count() == 1

    @pytest.mark.django_db
    def test_links_of_another_workspace_are_out_of_reach(self, session_client, workspace, create_user):
        other = Workspace.objects.create(name="Other", owner=create_user, slug="other-workspace")
        group = WorkspaceIdentityGroup.objects.create(workspace=other, group_name="Even7 - Dev", role=MEMBER)

        assert session_client.get(_url(workspace)).data == []
        response = session_client.patch(_url(workspace, group.id), {"role": ADMIN}, format="json")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert session_client.delete(_url(workspace, group.id)).status_code == status.HTTP_404_NOT_FOUND
        group.refresh_from_db()
        assert group.role == MEMBER

    @pytest.mark.django_db
    def test_members_list_shows_group_memberships_to_admins(self, session_client, workspace):
        user = _user("grouped@example.com", workspace)
        WorkspaceMember.objects.filter(member=user).update(is_identity_group_member=True)

        response = session_client.get(f"/api/workspaces/{workspace.slug}/members/")
        assert response.status_code == status.HTTP_200_OK
        flags = {str(row["member"]["id"]): row["is_identity_group_member"] for row in response.data}
        assert flags[str(user.id)] is True

    @pytest.mark.django_db
    def test_accepting_an_invite_makes_a_group_membership_direct(self, workspace):
        user = _user("grouped@example.com", workspace, role=GUEST)
        WorkspaceMember.objects.filter(member=user).update(is_identity_group_member=True, is_active=False)
        invite = WorkspaceMemberInvite.objects.create(workspace=workspace, email=user.email, token="token", role=MEMBER)

        response = _client(user).post(
            "/api/users/me/workspaces/invitations/", {"invitations": [str(invite.id)]}, format="json"
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

        member = WorkspaceMember.objects.get(workspace=workspace, member=user)
        assert (member.is_active, member.role, member.is_identity_group_member) == (True, MEMBER, False)

    @pytest.mark.django_db
    def test_admins_cannot_set_the_group_flag_through_the_member_endpoint(self, session_client, workspace):
        user = _user("direct@example.com", workspace)
        member = WorkspaceMember.objects.get(member=user)
        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/members/{member.id}/",
            {"role": MEMBER, "is_identity_group_member": True},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        member.refresh_from_db()
        assert member.is_identity_group_member is False
