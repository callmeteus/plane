# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin activation, settings, project links, sync runs and the external object map (see ``plane/plugins``).

- :class:`InstancePlugin`: an instance admin enabled (or disabled) an installed plugin and set its instance options.
- :class:`WorkspacePlugin`: a workspace enabled a plugin and stores its settings (secrets encrypted) and the result
  of its last connection test.
- :class:`ProjectPluginLink`: a project is linked to something in the plugin's service (e.g. a Jira board) and
  imports from it periodically.
- :class:`PluginSyncRun`: one sync of a link (kept 30 days).
- :class:`ExternalObjectMap`: which Plane object an external object was imported as (idempotent upserts). Kept
  when a link is removed, so relinking does not duplicate items.
"""

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel


class InstancePlugin(BaseModel):
    plugin_id = models.CharField(max_length=64)
    is_enabled = models.BooleanField(default=False)
    # instance options ({key: value} per ``Plugin.get_instance_settings_schema()``; secrets encrypted)
    settings = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "Instance Plugin"
        verbose_name_plural = "Instance Plugins"
        db_table = "instance_plugins"
        ordering = ("plugin_id",)
        constraints = [
            models.UniqueConstraint(
                fields=["plugin_id"], condition=Q(deleted_at__isnull=True), name="instance_plugin_unique_id"
            )
        ]

    def __str__(self):
        return f"{self.plugin_id} enabled={self.is_enabled}"


class WorkspacePlugin(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plugins")
    plugin_id = models.CharField(max_length=64)
    is_enabled = models.BooleanField(default=False)
    # {key: value}; ``secret`` fields hold encrypt_data() output. Never returned as is (see plane.plugins.config)
    settings = models.JSONField(default=dict, blank=True)
    # the last "Test connection" (shown to instance admins in God Mode)
    last_test_ok = models.BooleanField(null=True, blank=True)
    last_test_message = models.TextField(blank=True, default="")
    last_tested_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Workspace Plugin"
        verbose_name_plural = "Workspace Plugins"
        db_table = "workspace_plugins"
        ordering = ("plugin_id",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "plugin_id"],
                condition=Q(deleted_at__isnull=True),
                name="workspace_plugin_unique_id",
            )
        ]

    def __str__(self):
        return f"{self.plugin_id} <{self.workspace_id}>"


class ProjectPluginLink(BaseModel):
    STATUS_IDLE = "idle"
    STATUS_SYNCING = "syncing"
    STATUS_SUCCESS = "success"
    STATUS_PARTIAL = "partial"
    STATUS_ERROR = "error"
    STATUS_CHOICES = (
        (STATUS_IDLE, "Idle"),
        (STATUS_SYNCING, "Syncing"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_PARTIAL, "Partial"),
        (STATUS_ERROR, "Error"),
    )

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plugin_links")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plugin_links")
    plugin_id = models.CharField(max_length=64)
    is_enabled = models.BooleanField(default=True)
    # {key: value} per the plugin's project schema (+ status_map, epic_mode, archive_deleted, ...)
    settings = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_IDLE)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(null=True, blank=True)
    # Opaque importer cursor (+ the framework's "_"-prefixed keys: pending parents, initial import done, ...)
    cursor = models.JSONField(default=dict, blank=True)
    sync_interval_minutes = models.PositiveIntegerField(default=15)
    next_sync_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Project Plugin Link"
        verbose_name_plural = "Project Plugin Links"
        db_table = "project_plugin_links"
        ordering = ("plugin_id",)
        constraints = [
            models.UniqueConstraint(
                fields=["project", "plugin_id"],
                condition=Q(deleted_at__isnull=True),
                name="project_plugin_link_unique_id",
            )
        ]
        indexes = [models.Index(fields=["is_enabled", "next_sync_at"], name="plugin_link_due_idx")]

    def __str__(self):
        return f"{self.plugin_id} <{self.project_id}>"


class PluginSyncRun(BaseModel):
    STATUS_RUNNING = "running"
    STATUS_SUCCESS = "success"
    STATUS_PARTIAL = "partial"
    STATUS_ERROR = "error"
    STATUS_SKIPPED = "skipped"
    STATUS_CHOICES = (
        (STATUS_RUNNING, "Running"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_PARTIAL, "Partial"),
        (STATUS_ERROR, "Error"),
        (STATUS_SKIPPED, "Skipped"),
    )
    TRIGGER_SCHEDULED = "scheduled"
    TRIGGER_MANUAL = "manual"
    TRIGGER_CHOICES = ((TRIGGER_SCHEDULED, "Scheduled"), (TRIGGER_MANUAL, "Manual"))

    link = models.ForeignKey("db.ProjectPluginLink", on_delete=models.CASCADE, related_name="runs")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="plugin_sync_runs")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="plugin_sync_runs")
    plugin_id = models.CharField(max_length=64)
    trigger = models.CharField(max_length=16, choices=TRIGGER_CHOICES, default=TRIGGER_SCHEDULED)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    # [{"external_id", "message"}] (capped); warnings: [str] (capped)
    errors = models.JSONField(default=list, blank=True)
    warnings = models.JSONField(default=list, blank=True)
    # comments / attachments / cycles / modules counters
    details = models.JSONField(default=dict, blank=True)
    # the importer had more pages when the run stopped (the next run continues from the cursor)
    has_more = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Plugin Sync Run"
        verbose_name_plural = "Plugin Sync Runs"
        db_table = "plugin_sync_runs"
        ordering = ("-started_at",)
        indexes = [
            models.Index(fields=["link", "-started_at"], name="plugin_sync_run_link_idx"),
            models.Index(fields=["started_at"], name="plugin_sync_run_started_idx"),
        ]

    def __str__(self):
        return f"{self.plugin_id} {self.status} <{self.link_id}>"


class ExternalObjectMap(BaseModel):
    KIND_WORK_ITEM = "work_item"
    KIND_COMMENT = "comment"
    KIND_CYCLE = "cycle"
    KIND_MODULE = "module"
    KIND_LABEL = "label"
    KIND_ATTACHMENT = "attachment"
    KIND_CHOICES = (
        (KIND_WORK_ITEM, "Work item"),
        (KIND_COMMENT, "Comment"),
        (KIND_CYCLE, "Cycle"),
        (KIND_MODULE, "Module"),
        (KIND_LABEL, "Label"),
        (KIND_ATTACHMENT, "Attachment"),
    )

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="external_object_maps")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="external_object_maps")
    plugin_id = models.CharField(max_length=64)
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    external_id = models.CharField(max_length=255)
    object_id = models.UUIDField()
    # human key (e.g. "PROJ-12") and link of the external object, shown on the work item
    external_key = models.CharField(max_length=255, blank=True, default="")
    external_url = models.URLField(max_length=1000, blank=True, default="")
    external_updated_at = models.DateTimeField(null=True, blank=True)
    # hash of the last imported content: unchanged objects are skipped
    content_hash = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        verbose_name = "External Object Map"
        verbose_name_plural = "External Object Maps"
        db_table = "external_object_maps"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["project", "plugin_id", "kind", "external_id"],
                condition=Q(deleted_at__isnull=True),
                name="external_object_map_unique_id",
            )
        ]
        indexes = [models.Index(fields=["kind", "object_id"], name="external_object_map_object_idx")]

    def __str__(self):
        return f"{self.plugin_id}:{self.kind}:{self.external_id} -> {self.object_id}"
