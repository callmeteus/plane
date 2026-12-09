# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Identity provider groups linked to a workspace: their people join it when they sign in with the OIDC provider.

Only workspace admins see and manage the links. See ``plane.utils.identity_groups`` for how they are applied.
"""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers import WorkspaceIdentityGroupSerializer
from plane.db.models import Workspace, WorkspaceIdentityGroup

from ..base import BaseAPIView


class WorkspaceIdentityGroupEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        groups = WorkspaceIdentityGroup.objects.filter(workspace__slug=slug).order_by("group_name")
        return Response(WorkspaceIdentityGroupSerializer(groups, many=True).data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        serializer = WorkspaceIdentityGroupSerializer(data=request.data, context={"workspace_id": workspace.id})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save(workspace=workspace)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class WorkspaceIdentityGroupDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk):
        group = WorkspaceIdentityGroup.objects.get(pk=pk, workspace__slug=slug)
        serializer = WorkspaceIdentityGroupSerializer(
            group, data=request.data, partial=True, context={"workspace_id": group.workspace_id}
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        group = WorkspaceIdentityGroup.objects.get(pk=pk, workspace__slug=slug)
        group.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
