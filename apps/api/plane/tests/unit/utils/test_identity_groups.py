# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workspace memberships follow the identity provider groups linked to each workspace (plane.utils.identity_groups)."""

import pytest
from django.utils import timezone

from plane.db.models import (
    Project,
    ProjectMember,
    Team,
    TeamMember,
    User,
    Workspace,
    WorkspaceIdentityGroup,
    WorkspaceMember,
)
from plane.utils.identity_groups import parse_groups_claim, sync_identity_group_memberships

ADMIN, MEMBER, GUEST = 20, 15, 5
DEV, SRE = "Even7 - Dev", "Even7 - SRE"


@pytest.fixture
def person(db):
    return User.objects.create(email="person@example.com", username="person")


@pytest.fixture
def other_workspace(db, create_user):
    workspace = Workspace.objects.create(name="Other", owner=create_user, slug="other-workspace")
    WorkspaceMember.objects.create(workspace=workspace, member=create_user, role=ADMIN)
    return workspace


def _link(workspace, group_name, role=MEMBER):
    return WorkspaceIdentityGroup.objects.create(workspace=workspace, group_name=group_name, role=role)


def _membership(workspace, user):
    return WorkspaceMember.objects.get(workspace=workspace, member=user)


@pytest.mark.unit
class TestParseGroupsClaim:
    def test_keeps_string_entries(self):
        assert parse_groups_claim([DEV, SRE, DEV]) == [DEV, SRE]

    def test_drops_entries_that_are_not_strings(self):
        assert parse_groups_claim([DEV, 3, None, {"name": SRE}, "", ["x"]]) == [DEV]

    @pytest.mark.parametrize("value", [None, DEV, {"groups": [DEV]}, 42])
    def test_missing_or_non_list_claim_is_unknown(self, value):
        assert parse_groups_claim(value) is None

    def test_empty_list_means_no_group(self):
        assert parse_groups_claim([]) == []


@pytest.mark.unit
@pytest.mark.django_db
class TestSyncIdentityGroupMemberships:
    def test_creates_membership_with_the_highest_linked_role(self, workspace, person):
        _link(workspace, DEV, GUEST)
        _link(workspace, SRE, ADMIN)

        sync_identity_group_memberships(person, [DEV, SRE])

        member = _membership(workspace, person)
        assert member.is_active
        assert member.role == ADMIN
        assert member.is_identity_group_member

    def test_unlinked_groups_do_nothing(self, workspace, person):
        _link(workspace, DEV)

        sync_identity_group_memberships(person, ["Somebody else"])

        assert not WorkspaceMember.objects.filter(workspace=workspace, member=person).exists()

    def test_joins_every_linked_workspace(self, workspace, other_workspace, person):
        _link(workspace, DEV, MEMBER)
        _link(other_workspace, SRE, GUEST)

        sync_identity_group_memberships(person, [DEV, SRE])

        assert _membership(workspace, person).role == MEMBER
        assert _membership(other_workspace, person).role == GUEST

    def test_updates_the_role_of_a_group_membership(self, workspace, person):
        link = _link(workspace, DEV, MEMBER)
        sync_identity_group_memberships(person, [DEV])

        link.role = ADMIN
        link.save()
        sync_identity_group_memberships(person, [DEV])

        assert _membership(workspace, person).role == ADMIN

    def test_demoting_to_guest_caps_project_roles(self, workspace, person, create_user):
        _link(workspace, DEV, MEMBER)
        sync_identity_group_memberships(person, [DEV])
        project = Project.objects.create(name="Apollo", identifier="APL", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=ADMIN)
        ProjectMember.objects.create(project=project, workspace=workspace, member=person, role=MEMBER)

        WorkspaceIdentityGroup.objects.filter(group_name=DEV).update(role=GUEST)
        sync_identity_group_memberships(person, [DEV])

        assert _membership(workspace, person).role == GUEST
        assert ProjectMember.objects.get(project=project, member=person).role == GUEST

    def test_reactivates_a_removed_group_membership(self, workspace, person):
        _link(workspace, DEV, MEMBER)
        WorkspaceMember.objects.create(
            workspace=workspace, member=person, role=GUEST, is_active=False, is_identity_group_member=True
        )

        sync_identity_group_memberships(person, [DEV])

        member = _membership(workspace, person)
        assert member.is_active
        assert member.role == MEMBER
        assert member.is_identity_group_member

    def test_reactivates_a_manually_removed_member_as_group_member(self, workspace, person):
        _link(workspace, DEV, MEMBER)
        WorkspaceMember.objects.create(workspace=workspace, member=person, role=ADMIN, is_active=False)

        sync_identity_group_memberships(person, [DEV])

        member = _membership(workspace, person)
        assert member.is_active
        assert member.role == MEMBER
        assert member.is_identity_group_member

    def test_direct_member_is_untouched(self, workspace, person):
        _link(workspace, DEV, ADMIN)
        WorkspaceMember.objects.create(workspace=workspace, member=person, role=GUEST)

        sync_identity_group_memberships(person, [DEV])
        member = _membership(workspace, person)
        assert (member.role, member.is_active, member.is_identity_group_member) == (GUEST, True, False)

        # nor removed once they are no longer in the group
        sync_identity_group_memberships(person, [])
        member = _membership(workspace, person)
        assert (member.role, member.is_active, member.is_identity_group_member) == (GUEST, True, False)

    def test_removes_the_member_once_out_of_every_linked_group(self, workspace, person, create_user):
        _link(workspace, DEV, MEMBER)
        sync_identity_group_memberships(person, [DEV])
        project = Project.objects.create(name="Apollo", identifier="APL", workspace=workspace, created_by=create_user)
        ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=ADMIN)
        ProjectMember.objects.create(project=project, workspace=workspace, member=person, role=MEMBER)
        team = Team.objects.create(name="Design", workspace=workspace)
        TeamMember.objects.create(team=team, workspace=workspace, member=person)

        sync_identity_group_memberships(person, [SRE])

        member = _membership(workspace, person)
        assert not member.is_active
        assert not ProjectMember.objects.get(project=project, member=person).is_active
        assert not TeamMember.objects.filter(team=team, member=person).exists()

    def test_removes_the_member_once_the_link_is_deleted(self, workspace, person):
        link = _link(workspace, DEV, MEMBER)
        sync_identity_group_memberships(person, [DEV])

        link.delete()
        sync_identity_group_memberships(person, [DEV])

        assert not _membership(workspace, person).is_active

    def test_keeps_a_group_membership_while_another_linked_group_remains(self, workspace, person):
        _link(workspace, DEV, ADMIN)
        _link(workspace, SRE, MEMBER)
        sync_identity_group_memberships(person, [DEV, SRE])

        sync_identity_group_memberships(person, [SRE])

        member = _membership(workspace, person)
        assert member.is_active
        assert member.role == MEMBER

    def test_never_removes_the_only_workspace_admin(self, person):
        workspace = Workspace.objects.create(name="Solo", owner=person, slug="solo-workspace")
        _link(workspace, DEV, ADMIN)
        sync_identity_group_memberships(person, [DEV])

        sync_identity_group_memberships(person, [])

        member = _membership(workspace, person)
        assert member.is_active
        assert member.role == ADMIN

    def test_never_demotes_the_only_workspace_admin(self, person):
        workspace = Workspace.objects.create(name="Solo", owner=person, slug="solo-workspace")
        link = _link(workspace, DEV, ADMIN)
        sync_identity_group_memberships(person, [DEV])

        link.role = MEMBER
        link.save()
        sync_identity_group_memberships(person, [DEV])

        assert _membership(workspace, person).role == ADMIN

    def test_ignores_links_of_deleted_workspaces(self, other_workspace, person):
        _link(other_workspace, DEV, MEMBER)
        Workspace.objects.filter(pk=other_workspace.pk).update(deleted_at=timezone.now())

        sync_identity_group_memberships(person, [DEV])

        assert not WorkspaceMember.objects.filter(member=person).exists()
