# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Changes to a workspace membership that must also update what depends on it (projects, teams).

Shared by the workspace member endpoints and the identity provider group sync, so both apply the same rules.
"""

# Django imports
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

# Module imports
from plane.db.models import Project, ProjectMember, WorkspaceMember
from plane.utils.team_access import remove_member_from_workspace_teams, sync_team_project_access

ADMIN_ROLE = 20
GUEST_ROLE = 5


def is_sole_admin_of_any_project(workspace_id, user_id):
    """Whether the user is the only member, and an admin, of a project in the workspace."""
    return (
        Project.objects.annotate(
            total_members=Count("project_projectmember"),
            member_with_role=Count(
                "project_projectmember",
                filter=Q(project_projectmember__member_id=user_id, project_projectmember__role=ADMIN_ROLE),
            ),
        )
        .filter(total_members=1, member_with_role=1, workspace_id=workspace_id)
        .exists()
    )


def is_only_workspace_admin(workspace_member):
    """Whether the member is an active admin and no other active admin is left in the workspace."""
    return (
        workspace_member.is_active
        and workspace_member.role == ADMIN_ROLE
        and not WorkspaceMember.objects.filter(
            workspace_id=workspace_member.workspace_id, role=ADMIN_ROLE, is_active=True
        )
        .exclude(pk=workspace_member.pk)
        .exists()
    )


def set_workspace_member_role(workspace_member, role):
    """Change a member's workspace role and apply it to their projects.

    A guest can't hold any other project role, so demoting to guest downgrades every project membership; team grants
    are capped by the workspace role, so they are re-applied with the new one.
    """
    with transaction.atomic():
        if role == GUEST_ROLE:
            ProjectMember.objects.filter(
                workspace_id=workspace_member.workspace_id, member_id=workspace_member.member_id
            ).update(role=GUEST_ROLE, direct_role=None, updated_at=timezone.now())
        workspace_member.role = role
        # Write only these columns so a concurrent removal or view_props save isn't reverted.
        workspace_member.save(update_fields=["role", "updated_at", "updated_by"])
        sync_team_project_access(workspace_member.workspace_id, user_ids=[workspace_member.member_id])


def deactivate_workspace_member(workspace_member):
    """Remove a member from a workspace: leave its projects and teams, then deactivate the membership."""
    with transaction.atomic():
        ProjectMember.objects.filter(
            workspace_id=workspace_member.workspace_id, member_id=workspace_member.member_id, is_active=True
        ).update(is_active=False, updated_at=timezone.now())
        remove_member_from_workspace_teams(workspace_member.workspace_id, workspace_member.member_id)
        workspace_member.is_active = False
        workspace_member.save(update_fields=["is_active", "updated_at", "updated_by"])
