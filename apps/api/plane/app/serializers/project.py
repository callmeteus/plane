# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Python imports
import re

# Module imports
from .base import BaseSerializer, DynamicBaseSerializer
from django.db.models import Max
from plane.app.serializers.workspace import WorkspaceLiteSerializer
from plane.app.serializers.user import UserLiteSerializer, UserAdminLiteSerializer
from plane.db.models import (
    Project,
    ProjectMember,
    ProjectMemberInvite,
    ProjectIdentifier,
    DeployBoard,
    ProjectPublicMember,
    IssueSequence,
    WorkspaceMember,
    FileAsset,
)
from plane.utils.content_validator import (
    validate_html_content,
)
from plane.utils.project_logo import get_logo_image_asset_id, release_project_logo_asset


class ProjectSerializer(BaseSerializer):
    workspace_detail = WorkspaceLiteSerializer(source="workspace", read_only=True)
    inbox_view = serializers.BooleanField(read_only=True, source="intake_view")

    class Meta:
        model = Project
        fields = "__all__"
        # Audit fields are set server-side by BaseModel.save().
        read_only_fields = ["workspace", "deleted_at", "created_by", "updated_by"]

    def validate_name(self, name):
        project_id = self.instance.id if self.instance else None
        workspace_id = self.context["workspace_id"]

        if re.match(Project.FORBIDDEN_IDENTIFIER_CHARS_PATTERN, name):
            raise serializers.ValidationError(detail="PROJECT_NAME_CANNOT_CONTAIN_SPECIAL_CHARACTERS")

        project = Project.objects.filter(name=name, workspace_id=workspace_id)

        if project_id:
            project = project.exclude(id=project_id)

        if project.exists():
            raise serializers.ValidationError(
                detail="PROJECT_NAME_ALREADY_EXIST",
            )

        return name

    def validate_identifier(self, identifier):
        project_id = self.instance.id if self.instance else None
        workspace_id = self.context["workspace_id"]

        if re.match(Project.FORBIDDEN_IDENTIFIER_CHARS_PATTERN, identifier):
            raise serializers.ValidationError(detail="PROJECT_IDENTIFIER_CANNOT_CONTAIN_SPECIAL_CHARACTERS")

        project = Project.objects.filter(identifier=identifier, workspace_id=workspace_id)

        if project_id:
            project = project.exclude(id=project_id)

        if project.exists():
            raise serializers.ValidationError(
                detail="PROJECT_IDENTIFIER_ALREADY_EXIST",
            )

        return identifier

    def validate_logo_props(self, logo_props):
        if not isinstance(logo_props, dict) or logo_props.get("in_use") != "image":
            # An emoji or icon logo: drop any image left over from an earlier logo
            if isinstance(logo_props, dict) and "image" in logo_props:
                logo_props = {key: value for key, value in logo_props.items() if key != "image"}
            return logo_props

        asset_id = get_logo_image_asset_id(logo_props)
        if asset_id is None:
            raise serializers.ValidationError("A custom logo needs the id of an uploaded image.")

        project_id = self.instance.id if self.instance else None
        asset = FileAsset.objects.filter(
            id=asset_id,
            workspace_id=self.context["workspace_id"],
            entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO,
            is_uploaded=True,
        ).first()
        if asset is None:
            raise serializers.ValidationError("The custom logo image was not found.")
        # The image is either already this project's, or an unbound upload by the caller
        # (the create modal uploads it before the project exists)
        if asset.project_id is not None:
            if project_id is None or asset.project_id != project_id:
                raise serializers.ValidationError("The custom logo image belongs to another project.")
        elif asset.created_by_id is None or asset.created_by_id != self.context.get("user_id"):
            raise serializers.ValidationError("The custom logo image was not found.")

        self._logo_asset = asset
        return {
            **{key: value for key, value in logo_props.items() if key not in ("emoji", "icon")},
            "in_use": "image",
            "image": {"asset_id": str(asset.id), "url": asset.asset_url},
        }

    def _sync_logo_asset(self, project, previous_logo_props):
        """Bind the new logo image to the project and release the one it replaced."""
        new_asset_id = get_logo_image_asset_id(project.logo_props)
        asset = getattr(self, "_logo_asset", None)
        if asset is not None and new_asset_id == str(asset.id) and asset.project_id is None:
            FileAsset.objects.filter(id=asset.id, project_id__isnull=True).update(project_id=project.id)
        previous_asset_id = get_logo_image_asset_id(previous_logo_props)
        if previous_asset_id and previous_asset_id != new_asset_id:
            release_project_logo_asset(previous_asset_id, project.id)

    def validate(self, data):
        # project_lead / default_assignee must be active members of the workspace
        for field in ("project_lead", "default_assignee"):
            user = data.get(field)
            # an unchanged assignment may be resent after the user left the workspace
            if user is not None and self.instance and getattr(self.instance, f"{field}_id") == user.pk:
                continue
            if user is not None and not WorkspaceMember.objects.filter(
                workspace_id=self.context["workspace_id"], member=user, is_active=True
            ).exists():
                raise serializers.ValidationError({field: "The provided user is not a member of this workspace."})

        # Validate description content for security
        if "description_html" in data and data["description_html"]:
            is_valid, error_msg, sanitized_html = validate_html_content(str(data["description_html"]))
            # Update the data with sanitized HTML if available
            if sanitized_html is not None:
                data["description_html"] = sanitized_html

            if not is_valid:
                raise serializers.ValidationError({"error": "html content is not valid"})

        return data

    def create(self, validated_data):
        workspace_id = self.context["workspace_id"]

        project = Project.objects.create(**validated_data, workspace_id=workspace_id)

        ProjectIdentifier.objects.create(name=project.identifier, project=project, workspace_id=workspace_id)

        self._sync_logo_asset(project, previous_logo_props=None)

        return project

    def update(self, instance, validated_data):
        previous_logo_props = instance.logo_props
        project = super().update(instance, validated_data)
        if "logo_props" in validated_data:
            self._sync_logo_asset(project, previous_logo_props=previous_logo_props)
        return project


class ProjectLiteSerializer(BaseSerializer):
    class Meta:
        model = Project
        fields = [
            "id",
            "identifier",
            "name",
            "cover_image",
            "cover_image_url",
            "logo_props",
            "description",
        ]
        read_only_fields = fields


class ProjectListSerializer(DynamicBaseSerializer):
    is_favorite = serializers.BooleanField(read_only=True)
    sort_order = serializers.FloatField(read_only=True)
    member_role = serializers.IntegerField(read_only=True)
    anchor = serializers.CharField(read_only=True)
    members = serializers.SerializerMethodField()
    cover_image_url = serializers.CharField(read_only=True)
    inbox_view = serializers.BooleanField(read_only=True, source="intake_view")
    next_work_item_sequence = serializers.SerializerMethodField()

    def get_members(self, obj):
        project_members = getattr(obj, "members_list", None)
        if project_members is not None:
            # Filter members by the project ID
            return [member.member_id for member in project_members if member.is_active and not member.member.is_bot]
        return []

    def get_next_work_item_sequence(self, obj):
        """Get the next sequence ID that will be assigned to a new issue"""
        max_sequence = IssueSequence.objects.filter(project_id=obj.id).aggregate(max_seq=Max("sequence"))["max_seq"]
        return (max_sequence + 1) if max_sequence else 1

    class Meta:
        model = Project
        fields = "__all__"


class ProjectDetailSerializer(BaseSerializer):
    # workspace = WorkSpaceSerializer(read_only=True)
    default_assignee = UserLiteSerializer(read_only=True)
    project_lead = UserLiteSerializer(read_only=True)
    is_favorite = serializers.BooleanField(read_only=True)
    sort_order = serializers.FloatField(read_only=True)
    member_role = serializers.IntegerField(read_only=True)
    anchor = serializers.CharField(read_only=True)

    class Meta:
        model = Project
        fields = "__all__"


class ProjectMemberSerializer(BaseSerializer):
    workspace = WorkspaceLiteSerializer(read_only=True)
    project = ProjectLiteSerializer(read_only=True)
    member = UserLiteSerializer(read_only=True)

    class Meta:
        model = ProjectMember
        fields = "__all__"
        # is_direct/direct_role are managed by plane.utils.team_access
        read_only_fields = ["deleted_at", "created_by", "updated_by", "is_direct", "direct_role"]


class ProjectMemberPreferenceSerializer(BaseSerializer):
    class Meta:
        model = ProjectMember
        fields = ["preferences", "project_id", "member_id", "workspace_id"]

    def validate_preferences(self, value):
        preferences = self.instance.preferences

        preferences.update(value)
        return preferences


class ProjectMemberAdminSerializer(BaseSerializer):
    workspace = WorkspaceLiteSerializer(read_only=True)
    project = ProjectLiteSerializer(read_only=True)
    member = UserAdminLiteSerializer(read_only=True)

    class Meta:
        model = ProjectMember
        fields = "__all__"
        read_only_fields = ["is_direct", "direct_role"]


class ProjectMemberRoleSerializer(DynamicBaseSerializer):
    original_role = serializers.IntegerField(source="role", read_only=True)

    class Meta:
        model = ProjectMember
        fields = ("id", "role", "member", "project", "original_role", "is_direct", "created_at")
        read_only_fields = ["original_role", "is_direct", "created_at"]


class ProjectMemberInviteSerializer(BaseSerializer):
    project = ProjectLiteSerializer(read_only=True)
    workspace = WorkspaceLiteSerializer(read_only=True)

    class Meta:
        model = ProjectMemberInvite
        fields = "__all__"


class ProjectMemberInvitePublicSerializer(BaseSerializer):
    """Safe read-only serializer for the public project invite GET endpoint.

    Intentionally excludes ``email`` and ``token`` so that an unauthenticated
    caller cannot retrieve the invitee's email address or the acceptance token
    (GHSA-2r58-hgv7-635q).
    """

    project = ProjectLiteSerializer(read_only=True)
    workspace = WorkspaceLiteSerializer(read_only=True)

    class Meta:
        model = ProjectMemberInvite
        fields = [
            "id",
            "project",
            "workspace",
            "role",
            "message",
            "accepted",
            "responded_at",
        ]
        read_only_fields = fields


class ProjectIdentifierSerializer(BaseSerializer):
    class Meta:
        model = ProjectIdentifier
        fields = "__all__"


class ProjectMemberLiteSerializer(BaseSerializer):
    member = UserLiteSerializer(read_only=True)
    is_subscribed = serializers.BooleanField(read_only=True)

    class Meta:
        model = ProjectMember
        fields = ["member", "id", "is_subscribed"]
        read_only_fields = fields


class DeployBoardSerializer(BaseSerializer):
    project_details = ProjectLiteSerializer(read_only=True, source="project")
    workspace_detail = WorkspaceLiteSerializer(read_only=True, source="workspace")

    class Meta:
        model = DeployBoard
        fields = "__all__"
        # The published entity is fixed when the board is created from the URL project.
        read_only_fields = ["workspace", "project", "anchor", "entity_identifier", "entity_name"]

    def validate_intake(self, intake):
        # A board can only publish an intake from its own project.
        if intake and intake.project_id != getattr(self.instance, "project_id", None):
            raise serializers.ValidationError("Intake is not valid please pass a valid intake")
        return intake


class ProjectPublicMemberSerializer(BaseSerializer):
    class Meta:
        model = ProjectPublicMember
        fields = "__all__"
        read_only_fields = ["workspace", "project", "member"]
