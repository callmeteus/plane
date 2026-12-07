# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Keep project memberships in line with the project roles granted to teams.

Every permission check reads ``ProjectMember`` rows, so a team's access to a project is materialized as
``ProjectMember`` rows for the team's members. Each row keeps its direct grant apart from the team grants:

- ``is_direct``: the member was added to the project directly (default for every row not created by teams)
- ``direct_role``: the direct role when a team raised ``role`` above it (null means it equals ``role``)

The effective ``role`` is the highest of the direct role and the roles of every team the member is in; the row
is deactivated once the member has neither. Workspace guests are capped at project guest, as for direct adds.
"""

# Django imports
from django.db import transaction
from django.db.models import Max, Min

# Module imports
from plane.db.models import ProjectMember, ProjectUserProperty, TeamMember, TeamProjectAccess, WorkspaceMember

GUEST_ROLE = 5


def team_roles_for(workspace_id, project_ids=None, user_ids=None):
    """Return ``{(project_id, user_id): highest team role}`` for members of the workspace's teams."""
    accesses = TeamProjectAccess.objects.filter(workspace_id=workspace_id, team__deleted_at__isnull=True)
    if project_ids is not None:
        accesses = accesses.filter(project_id__in=project_ids)

    roles = {}
    for access in accesses.values("project_id", "role", "team_id"):
        team_members = TeamMember.objects.filter(team_id=access["team_id"])
        if user_ids is not None:
            team_members = team_members.filter(member_id__in=user_ids)
        for member_id in team_members.values_list("member_id", flat=True):
            key = (access["project_id"], member_id)
            roles[key] = max(roles.get(key, 0), access["role"])
    return roles


def direct_role_of(project_member):
    """The role a project member was given directly, or None when they are only there through teams."""
    if project_member is None or not project_member.is_active or not project_member.is_direct:
        return None
    return project_member.direct_role if project_member.direct_role is not None else project_member.role


def sync_team_project_access(workspace_id, project_ids=None, user_ids=None):
    """Recompute the project memberships of the given projects/users (``None`` means all) in a workspace.

    Call it after any change to a team's members, a team's project access, or a member's direct access.
    """
    project_ids = list(project_ids) if project_ids is not None else None
    user_ids = list(user_ids) if user_ids is not None else None
    with transaction.atomic():
        team_roles = team_roles_for(workspace_id, project_ids=project_ids, user_ids=user_ids)

        # rows that teams may have to change: every row of the requested scope that a team granted or raised
        rows = ProjectMember.objects.filter(workspace_id=workspace_id, member__isnull=False).select_for_update()
        if project_ids is not None:
            rows = rows.filter(project_id__in=project_ids)
        if user_ids is not None:
            rows = rows.filter(member_id__in=user_ids)
        rows_by_key = {(row.project_id, row.member_id): row for row in rows}

        keys = set(team_roles) | {
            key for key, row in rows_by_key.items() if not row.is_direct or row.direct_role is not None
        }
        if not keys:
            return

        workspace_roles = dict(
            WorkspaceMember.objects.filter(
                workspace_id=workspace_id, member_id__in={user_id for _, user_id in keys}, is_active=True
            ).values_list("member_id", "role")
        )

        new_members = []
        for project_id, user_id in keys:
            row = rows_by_key.get((project_id, user_id))
            workspace_role = workspace_roles.get(user_id)
            team_role = team_roles.get((project_id, user_id)) if workspace_role is not None else None
            if team_role is not None and workspace_role == GUEST_ROLE:
                team_role = GUEST_ROLE
            direct_role = direct_role_of(row)
            effective_role = max(role for role in (direct_role, team_role, 0) if role is not None) or None

            if row is None:
                if effective_role is not None:
                    new_members.append(
                        ProjectMember(
                            project_id=project_id,
                            workspace_id=workspace_id,
                            member_id=user_id,
                            role=effective_role,
                            is_direct=False,
                        )
                    )
                continue

            if effective_role is None:
                if row.is_active:
                    row.is_active = False
                    row.direct_role = None
                    row.save(update_fields=["is_active", "direct_role", "updated_at"])
                continue

            row.is_direct = direct_role is not None
            row.direct_role = direct_role if direct_role not in (None, effective_role) else None
            row.role = effective_role
            row.is_active = True
            row.save(update_fields=["is_direct", "direct_role", "role", "is_active", "updated_at"])

        if new_members:
            _create_project_members(workspace_id, new_members)


def _create_project_members(workspace_id, new_members):
    ProjectMember.objects.bulk_create(new_members, batch_size=100, ignore_conflicts=True)

    # mirror ProjectMember.save(): new members get a project property placed before their other projects
    user_ids = {member.member_id for member in new_members}
    sort_orders = dict(
        ProjectUserProperty.objects.filter(workspace_id=workspace_id, user_id__in=user_ids)
        .values("user_id")
        .annotate(min_sort_order=Min("sort_order"))
        .values_list("user_id", "min_sort_order")
    )
    ProjectUserProperty.objects.bulk_create(
        [
            ProjectUserProperty(
                workspace_id=workspace_id,
                project_id=member.project_id,
                user_id=member.member_id,
                sort_order=(
                    sort_orders[member.member_id] - 10000 if sort_orders.get(member.member_id) is not None else 65535
                ),
            )
            for member in new_members
        ],
        batch_size=100,
        ignore_conflicts=True,
    )


def grant_direct_access(project_member, role):
    """Record a direct grant (or a new direct role) on an existing row, then let teams raise it if they grant more."""
    project_member.is_direct = True
    project_member.direct_role = None
    project_member.role = role
    project_member.is_active = True
    project_member.save(update_fields=["is_direct", "direct_role", "role", "is_active", "updated_at"])
    sync_team_project_access(
        project_member.workspace_id, project_ids=[project_member.project_id], user_ids=[project_member.member_id]
    )


def revoke_direct_access(project_member):
    """Remove a direct grant. The member stays in the project if a team still grants them access.

    Returns the refreshed row so callers can tell whether the member is still active.
    """
    project_member.is_direct = False
    project_member.direct_role = None
    project_member.save(update_fields=["is_direct", "direct_role", "updated_at"])
    sync_team_project_access(
        project_member.workspace_id, project_ids=[project_member.project_id], user_ids=[project_member.member_id]
    )
    project_member.refresh_from_db()
    return project_member


def highest_team_role(workspace_id, project_id, user_id):
    """The highest role any of the user's teams grants on the project, or None."""
    return TeamProjectAccess.objects.filter(
        workspace_id=workspace_id,
        project_id=project_id,
        team__deleted_at__isnull=True,
        team__team_members__member_id=user_id,
        team__team_members__deleted_at__isnull=True,
    ).aggregate(role=Max("role"))["role"]


def remove_member_from_workspace_teams(workspace_id, user_id):
    """Drop a member from every team of a workspace (used when they leave or are removed from it)."""
    TeamMember.objects.filter(workspace_id=workspace_id, member_id=user_id).delete()
