# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Keep workspace memberships in line with the identity provider groups linked to each workspace.

Workspace admins link groups of the OIDC provider (``WorkspaceIdentityGroup``) to their workspace, each with a
workspace role. At every OIDC sign in, the groups the provider sends for the person decide their memberships:

- a linked group the person is in gives them a membership with the highest role among their linked groups
  (created, or reactivated even if someone had removed them: the provider's group is the source of truth);
- memberships granted this way are flagged (``WorkspaceMember.is_identity_group_member``) and follow the groups: the
  role is updated, and the person is removed from the workspace once they are in no linked group anymore;
- memberships people got by invite (not flagged) are never changed or removed by this sync.

The same guards as the member endpoints apply: the last admin of a workspace and the sole admin of a project are
neither demoted nor removed (a warning is logged instead).
"""

# Python imports
import logging

# Django imports
from django.db import transaction

# Module imports
from plane.db.models import WorkspaceIdentityGroup, WorkspaceMember
from plane.utils.workspace_membership import (
    GUEST_ROLE,
    deactivate_workspace_member,
    is_only_workspace_admin,
    is_sole_admin_of_any_project,
    set_workspace_member_role,
)

logger = logging.getLogger("plane.authentication")


def parse_groups_claim(value):
    """The group names of a groups claim (a list of strings), ignoring entries that are not non-empty strings.

    Returns None when the claim is missing or is not a list: the provider did not say which groups the person is
    in (e.g. the scope is not mapped), which must not be read as "in no group" and remove them from workspaces.
    """
    if not isinstance(value, list):
        return None
    return sorted({group for group in value if isinstance(group, str) and group})


def mapped_workspace_roles(groups):
    """Return ``{workspace_id: highest role}`` for the workspaces linked to any of the groups."""
    roles = {}
    if not groups:
        return roles
    links = WorkspaceIdentityGroup.objects.filter(group_name__in=groups, workspace__deleted_at__isnull=True)
    for workspace_id, role in links.values_list("workspace_id", "role"):
        roles[workspace_id] = max(roles.get(workspace_id, 0), role)
    return roles


def _can_leave_role(member, role):
    """Whether the member's role can change to ``role`` without leaving a workspace or project without an admin."""
    if role < member.role and is_only_workspace_admin(member):
        logger.warning(
            "Identity group sync kept the role of the only admin of workspace %s (user %s)",
            member.workspace_id,
            member.member_id,
        )
        return False
    if role == GUEST_ROLE and is_sole_admin_of_any_project(member.workspace_id, member.member_id):
        logger.warning(
            "Identity group sync kept the role of the sole admin of a project in workspace %s (user %s)",
            member.workspace_id,
            member.member_id,
        )
        return False
    return True


def _can_remove(member):
    if is_only_workspace_admin(member) or is_sole_admin_of_any_project(member.workspace_id, member.member_id):
        logger.warning(
            "Identity group sync kept the only admin of workspace %s or of one of its projects (user %s)",
            member.workspace_id,
            member.member_id,
        )
        return False
    return True


def sync_identity_group_memberships(user, groups):
    """Apply the user's identity provider groups to their workspace memberships (see the module docstring)."""
    roles = mapped_workspace_roles(set(groups))

    with transaction.atomic():
        memberships = {
            member.workspace_id: member
            for member in WorkspaceMember.objects.select_for_update(of=("self",)).filter(
                member=user, workspace__deleted_at__isnull=True
            )
        }

        for workspace_id, role in roles.items():
            member = memberships.get(workspace_id)
            if member is None:
                WorkspaceMember.objects.create(
                    workspace_id=workspace_id, member=user, role=role, is_identity_group_member=True
                )
            elif not member.is_active:
                member.is_active = True
                member.role = role
                member.is_identity_group_member = True
                member.save(update_fields=["is_active", "role", "is_identity_group_member", "updated_at", "updated_by"])
            elif member.is_identity_group_member and member.role != role and _can_leave_role(member, role):
                set_workspace_member_role(member, role)
            # an active membership without the flag came from an invite: leave it alone

        for workspace_id, member in memberships.items():
            if workspace_id in roles or not member.is_active or not member.is_identity_group_member:
                continue
            if _can_remove(member):
                deactivate_workspace_member(member)
