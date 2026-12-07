# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Team, Workspace, WorkspacePermission
from plane.utils.workspace_permissions import (
    PERMISSION_KEYS,
    effective_workspace_permissions,
    workspace_permission_settings,
)

from ..base import BaseAPIView


def _serialize(workspace_id):
    return [{"key": key, **setting} for key, setting in workspace_permission_settings(workspace_id).items()]


class WorkspacePermissionEndpoint(BaseAPIView):
    """Workspace admins choose who, besides admins, may create projects, view analytics, export and invite."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        return Response(_serialize(workspace.id), status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, key):
        if key not in PERMISSION_KEYS:
            return Response({"error": "Unknown permission"}, status=status.HTTP_400_BAD_REQUEST)
        workspace = Workspace.objects.get(slug=slug)

        team_ids = request.data.get("team_ids")
        if team_ids is not None:
            if not isinstance(team_ids, list):
                return Response({"error": "team_ids must be a list"}, status=status.HTTP_400_BAD_REQUEST)
            teams = list(Team.objects.filter(workspace=workspace, pk__in=team_ids))
            if len(teams) != len(set(map(str, team_ids))):
                return Response({"error": "Unknown team"}, status=status.HTTP_400_BAD_REQUEST)

        members_allowed = request.data.get("members_allowed")
        if members_allowed is not None and not isinstance(members_allowed, bool):
            return Response({"error": "members_allowed must be a boolean"}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            permission, _ = WorkspacePermission.objects.get_or_create(workspace=workspace, key=key)
            if members_allowed is not None:
                permission.members_allowed = members_allowed
                permission.save(update_fields=["members_allowed", "updated_at"])
            if team_ids is not None:
                permission.teams.set(teams)
        return Response(_serialize(workspace.id), status=status.HTTP_200_OK)


class WorkspacePermissionMeEndpoint(BaseAPIView):
    """What the requesting user may do in the workspace, so the app can show or hide the matching actions."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        return Response(effective_workspace_permissions(request.user, slug), status=status.HTTP_200_OK)
