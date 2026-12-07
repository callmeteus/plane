# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workspace-level permissions that admins can restrict to teams (see ``WorkspacePermission``)."""

# Module imports
from plane.db.models import TeamMember, WorkspaceMember, WorkspacePermission

ADMIN_ROLE = 20
MEMBER_ROLE = 15
PERMISSION_KEYS = [key for key, _ in WorkspacePermission.Key.choices]


def workspace_permission_settings(workspace_id):
    """``{key: {"members_allowed": bool, "team_ids": [...]}}`` for every key, defaults included."""
    settings = {key: {"members_allowed": True, "team_ids": []} for key in PERMISSION_KEYS}
    for permission in WorkspacePermission.objects.filter(workspace_id=workspace_id).prefetch_related("teams"):
        settings[permission.key] = {
            "members_allowed": permission.members_allowed,
            "team_ids": [team.id for team in permission.teams.all() if team.deleted_at is None],
        }
    return settings


def effective_workspace_permissions(user, slug):
    """``{key: bool}``: what the user may do in the workspace."""
    workspace_member = (
        WorkspaceMember.objects.filter(workspace__slug=slug, member=user, is_active=True)
        .values("workspace_id", "role")
        .first()
    )
    if workspace_member is None:
        return {key: False for key in PERMISSION_KEYS}
    if workspace_member["role"] == ADMIN_ROLE:
        return {key: True for key in PERMISSION_KEYS}
    if workspace_member["role"] != MEMBER_ROLE:
        return {key: False for key in PERMISSION_KEYS}

    user_team_ids = set(
        TeamMember.objects.filter(
            workspace_id=workspace_member["workspace_id"], member=user, team__deleted_at__isnull=True
        ).values_list("team_id", flat=True)
    )
    return {
        key: setting["members_allowed"] or bool(user_team_ids & set(setting["team_ids"]))
        for key, setting in workspace_permission_settings(workspace_member["workspace_id"]).items()
    }


def has_workspace_permission(user, slug, key):
    return effective_workspace_permissions(user, slug).get(key, False)
