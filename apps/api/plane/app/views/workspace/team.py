# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Teams: groups of workspace members that can be given a role on projects.

Workspace admins manage every team; a team's leads can edit it and manage its members. Granting a team access to
a project is done from the project, by its admins. See ``plane.utils.team_access`` for how access is applied.
"""

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import TeamProjectAccessSerializer, TeamSerializer
from plane.db.models import Project, Team, TeamMember, TeamProjectAccess, Workspace, WorkspaceMember
from plane.utils.team_access import sync_team_project_access

from ..base import BaseAPIView

PROJECT_ROLES = {ROLE.ADMIN.value, ROLE.MEMBER.value, ROLE.GUEST.value}


def _is_workspace_admin(user, slug):
    return WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _can_manage_team(user, slug, team):
    return _is_workspace_admin(user, slug) or TeamMember.objects.filter(team=team, member=user, is_lead=True).exists()


def _parse_role(value):
    try:
        role = int(value)
    except (TypeError, ValueError):
        return None
    return role if role in PROJECT_ROLES else None


def _forbidden():
    return Response(
        {"error": "Only workspace admins and team leads can manage this team"}, status=status.HTTP_403_FORBIDDEN
    )


def _serialize_team(team):
    members = list(TeamMember.objects.filter(team=team).values("member_id", "is_lead"))
    return {
        **TeamSerializer(team).data,
        "member_ids": [member["member_id"] for member in members],
        "lead_ids": [member["member_id"] for member in members if member["is_lead"]],
        "project_ids": list(TeamProjectAccess.objects.filter(team=team).values_list("project_id", flat=True)),
    }


def _active_workspace_member_ids(slug, member_ids):
    return set(
        WorkspaceMember.objects.filter(workspace__slug=slug, member_id__in=member_ids, is_active=True).values_list(
            "member_id", flat=True
        )
    )


def _add_team_members(team, slug, member_ids, lead_ids=()):
    """Add (or update the lead flag of) members, then grant them the team's project access."""
    member_ids = {str(member_id) for member_id in member_ids} | {str(member_id) for member_id in lead_ids}
    valid_ids = _active_workspace_member_ids(slug, member_ids)
    if len(valid_ids) != len(member_ids):
        return False
    lead_ids = {str(member_id) for member_id in lead_ids}
    existing = {str(row.member_id): row for row in TeamMember.objects.filter(team=team, member_id__in=valid_ids)}
    for member_id in valid_ids:
        is_lead = str(member_id) in lead_ids
        row = existing.get(str(member_id))
        if row is None:
            TeamMember.objects.create(team=team, workspace_id=team.workspace_id, member_id=member_id, is_lead=is_lead)
        elif is_lead and not row.is_lead:
            row.is_lead = True
            row.save(update_fields=["is_lead", "updated_at"])
    project_ids = TeamProjectAccess.objects.filter(team=team).values_list("project_id", flat=True)
    sync_team_project_access(team.workspace_id, project_ids=project_ids, user_ids=valid_ids)
    return True


class TeamEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        teams = Team.objects.filter(workspace__slug=slug).order_by("name")
        return Response([_serialize_team(team) for team in teams], status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        serializer = TeamSerializer(data=request.data, context={"workspace_id": workspace.id})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            team = serializer.save(workspace=workspace)
            member_ids = request.data.get("member_ids", []) or []
            lead_ids = request.data.get("lead_ids", []) or []
            if not _add_team_members(team, slug, member_ids, lead_ids):
                transaction.set_rollback(True)
                return Response(
                    {"error": "Every team member must be an active workspace member"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(_serialize_team(team), status=status.HTTP_201_CREATED)


class TeamDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, team_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        return Response(_serialize_team(team), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, team_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        if not _can_manage_team(request.user, slug, team):
            return _forbidden()
        serializer = TeamSerializer(team, data=request.data, partial=True, context={"workspace_id": team.workspace_id})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(_serialize_team(team), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, team_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        project_ids = list(TeamProjectAccess.objects.filter(team=team).values_list("project_id", flat=True))
        member_ids = list(TeamMember.objects.filter(team=team).values_list("member_id", flat=True))
        with transaction.atomic():
            TeamProjectAccess.objects.filter(team=team).delete()
            TeamMember.objects.filter(team=team).delete()
            team.delete()
            sync_team_project_access(team.workspace_id, project_ids=project_ids, user_ids=member_ids)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeamMemberEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def post(self, request, slug, team_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        if not _can_manage_team(request.user, slug, team):
            return _forbidden()
        member_ids = request.data.get("member_ids", []) or []
        if not member_ids:
            return Response({"error": "member_ids is required"}, status=status.HTTP_400_BAD_REQUEST)
        lead_ids = member_ids if request.data.get("is_lead") else []
        with transaction.atomic():
            if not _add_team_members(team, slug, member_ids, lead_ids):
                transaction.set_rollback(True)
                return Response(
                    {"error": "Every team member must be an active workspace member"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(_serialize_team(team), status=status.HTTP_200_OK)


class TeamMemberDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def patch(self, request, slug, team_id, member_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        if not _can_manage_team(request.user, slug, team):
            return _forbidden()
        if "is_lead" not in request.data:
            return Response({"error": "is_lead is required"}, status=status.HTTP_400_BAD_REQUEST)
        team_member = TeamMember.objects.get(team=team, member_id=member_id)
        team_member.is_lead = bool(request.data.get("is_lead"))
        team_member.save(update_fields=["is_lead", "updated_at"])
        return Response(_serialize_team(team), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def delete(self, request, slug, team_id, member_id):
        team = Team.objects.get(pk=team_id, workspace__slug=slug)
        if not _can_manage_team(request.user, slug, team):
            return _forbidden()
        with transaction.atomic():
            TeamMember.objects.filter(team=team, member_id=member_id).delete()
            project_ids = TeamProjectAccess.objects.filter(team=team).values_list("project_id", flat=True)
            sync_team_project_access(team.workspace_id, project_ids=project_ids, user_ids=[member_id])
        return Response(_serialize_team(team), status=status.HTTP_200_OK)


class ProjectTeamAccessEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        accesses = TeamProjectAccess.objects.filter(
            workspace__slug=slug, project_id=project_id, team__deleted_at__isnull=True
        ).select_related("team")
        return Response(TeamProjectAccessSerializer(accesses, many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        project = Project.objects.get(pk=project_id, workspace__slug=slug)
        role = _parse_role(request.data.get("role", ROLE.MEMBER.value))
        if role is None:
            return Response({"error": "Invalid role"}, status=status.HTTP_400_BAD_REQUEST)
        team = Team.objects.filter(pk=request.data.get("team_id"), workspace_id=project.workspace_id).first()
        if team is None:
            return Response({"error": "Team not found"}, status=status.HTTP_400_BAD_REQUEST)
        if TeamProjectAccess.objects.filter(team=team, project=project).exists():
            return Response(
                {"error": "This team already has access to the project"}, status=status.HTTP_400_BAD_REQUEST
            )
        with transaction.atomic():
            access = TeamProjectAccess.objects.create(team=team, project=project, role=role)
            sync_team_project_access(
                project.workspace_id,
                project_ids=[project.id],
                user_ids=TeamMember.objects.filter(team=team).values_list("member_id", flat=True),
            )
        return Response(TeamProjectAccessSerializer(access).data, status=status.HTTP_201_CREATED)


class ProjectTeamAccessDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, pk):
        access = TeamProjectAccess.objects.get(pk=pk, workspace__slug=slug, project_id=project_id)
        role = _parse_role(request.data.get("role"))
        if role is None:
            return Response({"error": "Invalid role"}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            access.role = role
            access.save(update_fields=["role", "updated_at"])
            sync_team_project_access(
                access.workspace_id,
                project_ids=[access.project_id],
                user_ids=TeamMember.objects.filter(team_id=access.team_id).values_list("member_id", flat=True),
            )
        return Response(TeamProjectAccessSerializer(access).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, pk):
        access = TeamProjectAccess.objects.get(pk=pk, workspace__slug=slug, project_id=project_id)
        member_ids = list(TeamMember.objects.filter(team_id=access.team_id).values_list("member_id", flat=True))
        with transaction.atomic():
            access.delete()
            sync_team_project_access(access.workspace_id, project_ids=[access.project_id], user_ids=member_ids)
        return Response(status=status.HTTP_204_NO_CONTENT)
