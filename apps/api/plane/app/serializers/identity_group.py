# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import WorkspaceIdentityGroup

from .base import BaseSerializer

WORKSPACE_ROLES = (20, 15, 5)


class WorkspaceIdentityGroupSerializer(BaseSerializer):
    class Meta:
        model = WorkspaceIdentityGroup
        fields = ["id", "workspace", "group_name", "role", "created_at", "updated_at"]
        read_only_fields = ["id", "workspace", "created_at", "updated_at"]

    def validate_group_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Group name is required")
        duplicates = WorkspaceIdentityGroup.objects.filter(
            workspace_id=self.context.get("workspace_id"), group_name=value
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("This group is already linked to the workspace")
        return value

    def validate_role(self, value):
        if value not in WORKSPACE_ROLES:
            raise serializers.ValidationError("Invalid role")
        return value
