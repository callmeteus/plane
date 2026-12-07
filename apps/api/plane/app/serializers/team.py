# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import Team, TeamProjectAccess

from .base import BaseSerializer


class TeamSerializer(BaseSerializer):
    class Meta:
        model = Team
        fields = ["id", "name", "description", "logo_props", "workspace", "created_at", "updated_at"]
        read_only_fields = ["id", "workspace", "created_at", "updated_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Team name is required")
        workspace_id = self.context.get("workspace_id")
        duplicates = Team.objects.filter(workspace_id=workspace_id, name__iexact=value)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("A team with this name already exists")
        return value


class TeamProjectAccessSerializer(BaseSerializer):
    team_name = serializers.CharField(source="team.name", read_only=True)

    class Meta:
        model = TeamProjectAccess
        fields = ["id", "team", "team_name", "project", "role", "created_at"]
        read_only_fields = ["id", "team_name", "project", "created_at"]
