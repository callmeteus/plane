# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel
from .project import ROLE_CHOICES, ProjectBaseModel


class TeamMember(BaseModel):
    """A workspace member's membership in a team. Leads can manage the team's members."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workspace_team_members")
    team = models.ForeignKey("db.Team", on_delete=models.CASCADE, related_name="team_members")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_memberships")
    is_lead = models.BooleanField(default=False)

    class Meta:
        unique_together = ["team", "member", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(deleted_at__isnull=True),
                name="team_member_unique_team_member_when_deleted_at_null",
            )
        ]
        verbose_name = "Team Member"
        verbose_name_plural = "Team Members"
        db_table = "team_members"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.member_id} <{self.team_id}>"


class TeamProjectAccess(ProjectBaseModel):
    """A role on a project granted to every member of a team."""

    team = models.ForeignKey("db.Team", on_delete=models.CASCADE, related_name="project_accesses")
    role = models.PositiveSmallIntegerField(choices=ROLE_CHOICES, default=15)

    class Meta:
        unique_together = ["team", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["team", "project"],
                condition=Q(deleted_at__isnull=True),
                name="team_project_access_unique_team_project_when_deleted_at_null",
            )
        ]
        verbose_name = "Team Project Access"
        verbose_name_plural = "Team Project Accesses"
        db_table = "team_project_accesses"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.team_id} <{self.project_id}> {self.role}"


class WorkspacePermission(BaseModel):
    """Who, besides workspace admins, may perform a workspace-level action.

    Admins always may and guests never may; members may when ``members_allowed`` is on, or when they belong to one
    of ``teams``. A workspace without a row for a key keeps the default (every member allowed).
    """

    class Key(models.TextChoices):
        CREATE_PROJECTS = "create_projects", "Create projects"
        VIEW_ANALYTICS = "view_analytics", "View analytics"
        EXPORT_DATA = "export_data", "Export data"
        INVITE_MEMBERS = "invite_members", "Invite members"

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workspace_permissions")
    key = models.CharField(max_length=64, choices=Key.choices)
    members_allowed = models.BooleanField(default=True)
    teams = models.ManyToManyField("db.Team", blank=True, related_name="workspace_permissions")

    class Meta:
        unique_together = ["workspace", "key", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "key"],
                condition=Q(deleted_at__isnull=True),
                name="workspace_permission_unique_workspace_key_when_deleted_at_null",
            )
        ]
        verbose_name = "Workspace Permission"
        verbose_name_plural = "Workspace Permissions"
        db_table = "workspace_permissions"
        ordering = ("key",)

    def __str__(self):
        return f"{self.workspace_id} {self.key}"
