# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project settings → Automations → GitHub: the project's GitHub automation rules.

Project admins (and workspace admins who are members of the project) create, edit, reorder and delete
rules; project members can read them. The rules are applied by ``plane.utils.github_automations``.
"""

# Django imports
from django.db import transaction
from django.db.models import Max

# Third party imports
from rest_framework import serializers, status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import ProjectGitHubAutomation, State, WorkspaceGitHubInstallation
from plane.utils.github_automations import STATE_GROUPS

from ..base import BaseAPIView

MAX_FROM_STATES = 100
SORT_ORDER_STEP = 1000


class ProjectGitHubAutomationSerializer(serializers.ModelSerializer):
    to_state_id = serializers.PrimaryKeyRelatedField(source="to_state", queryset=State.objects.all())
    from_state_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, max_length=MAX_FROM_STATES
    )
    from_state_groups = serializers.ListField(
        child=serializers.ChoiceField(choices=STATE_GROUPS), required=False, allow_empty=True
    )
    sort_order = serializers.FloatField(required=False)

    class Meta:
        model = ProjectGitHubAutomation
        fields = [
            "id",
            "name",
            "is_enabled",
            "trigger",
            "from_state_ids",
            "from_state_groups",
            "to_state_id",
            "sort_order",
            "project_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project_id", "created_at", "updated_at"]

    def validate_from_state_ids(self, value):
        ids = list(dict.fromkeys(str(state_id) for state_id in value))
        if not ids:
            return []
        found = {
            str(state_id)
            for state_id in State.objects.filter(project_id=self.context["project_id"], id__in=ids).values_list(
                "id", flat=True
            )
        }
        if len(found) != len(ids):
            raise serializers.ValidationError("Every state must belong to the project.")
        return ids

    def validate_from_state_groups(self, value):
        return list(dict.fromkeys(value))

    def validate_to_state_id(self, value):
        if str(value.project_id) != str(self.context["project_id"]):
            raise serializers.ValidationError("The state must belong to the project.")
        return value


def _rules(slug, project_id):
    return (
        ProjectGitHubAutomation.objects.filter(workspace__slug=slug, project_id=project_id)
        .select_related("to_state")
        .order_by("sort_order", "created_at")
    )


class ProjectGitHubAutomationEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return Response(
            {
                "is_connected": WorkspaceGitHubInstallation.objects.filter(workspace__slug=slug).exists(),
                "automations": ProjectGitHubAutomationSerializer(_rules(slug, project_id), many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        serializer = ProjectGitHubAutomationSerializer(data=request.data, context={"project_id": project_id})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        sort_order = serializer.validated_data.get("sort_order")
        if sort_order is None:
            # new rules go last: earlier rules win
            largest = _rules(slug, project_id).aggregate(largest=Max("sort_order"))["largest"]
            sort_order = (largest or 0) + SORT_ORDER_STEP
        serializer.save(project_id=project_id, sort_order=sort_order)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ProjectGitHubAutomationDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, pk):
        rule = _rules(slug, project_id).filter(pk=pk).first()
        if rule is None:
            return Response({"error": "Automation not found"}, status=status.HTTP_404_NOT_FOUND)
        serializer = ProjectGitHubAutomationSerializer(
            rule, data=request.data, partial=True, context={"project_id": project_id}
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, pk):
        rule = _rules(slug, project_id).filter(pk=pk).first()
        if rule is None:
            return Response({"error": "Automation not found"}, status=status.HTTP_404_NOT_FOUND)
        rule.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectGitHubAutomationReorderEndpoint(BaseAPIView):
    """``POST {"ids": [...]}``: every rule of the project, in the new order (first match wins)."""

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        ids = request.data.get("ids") if isinstance(request.data, dict) else None
        if not isinstance(ids, list) or not all(isinstance(rule_id, str) for rule_id in ids):
            return Response({"error": "ids must be a list of automation ids"}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            rules = {str(rule.id): rule for rule in _rules(slug, project_id).select_for_update(of=("self",))}
            if len(ids) != len(set(ids)) or set(ids) != set(rules):
                return Response(
                    {"error": "ids must list every automation of the project exactly once"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            for index, rule_id in enumerate(ids):
                rules[rule_id].sort_order = (index + 1) * SORT_ORDER_STEP
            ProjectGitHubAutomation.objects.bulk_update(list(rules.values()), ["sort_order"])
        return Response(
            ProjectGitHubAutomationSerializer(_rules(slug, project_id), many=True).data, status=status.HTTP_200_OK
        )
