# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Automation rules (Jira-like "when / if / then") and their execution log.

A rule belongs to a project (``scope="project"``) or to the whole workspace (``scope="workspace"``, optionally
limited to ``project_ids``). Its trigger, conditions and actions are JSON documents validated against the
registry in ``plane.utils.automation.registry`` and executed by ``plane.utils.automation.engine``.
"""

# Django imports
from django.db import models

# Module imports
from .base import BaseModel


def default_conditions():
    return {"match": "all", "items": []}


class AutomationRule(BaseModel):
    SCOPE_PROJECT = "project"
    SCOPE_WORKSPACE = "workspace"
    SCOPE_CHOICES = ((SCOPE_PROJECT, "Project"), (SCOPE_WORKSPACE, "Workspace"))

    RUN_AS_AUTOMATION = "automation"
    RUN_AS_OWNER = "owner"
    RUN_AS_CHOICES = ((RUN_AS_AUTOMATION, "Automation"), (RUN_AS_OWNER, "Owner"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="automation_rules")
    # set for project rules only
    project = models.ForeignKey(
        "db.Project", on_delete=models.CASCADE, related_name="automation_rules", null=True, blank=True
    )
    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES, default=SCOPE_PROJECT)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    is_enabled = models.BooleanField(default=True)
    # workspace rules: ids (strings) of the projects the rule applies to; empty = every project
    project_ids = models.JSONField(default=list, blank=True)
    trigger_type = models.CharField(max_length=64)
    trigger_config = models.JSONField(default=dict, blank=True)
    conditions = models.JSONField(default=default_conditions, blank=True)
    actions = models.JSONField(default=list, blank=True)
    allow_automation_triggers = models.BooleanField(default=False)
    run_as = models.CharField(max_length=16, choices=RUN_AS_CHOICES, default=RUN_AS_AUTOMATION)
    sort_order = models.FloatField(default=65535)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_run_status = models.CharField(max_length=16, null=True, blank=True)
    run_count = models.PositiveIntegerField(default=0)
    # scheduled / due_date_approaching rules: when the scheduler runs them next
    next_run_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Automation Rule"
        verbose_name_plural = "Automation Rules"
        db_table = "automation_rules"
        ordering = ("sort_order", "created_at")
        indexes = [
            models.Index(fields=["workspace", "trigger_type", "is_enabled"], name="automation_rule_lookup_idx"),
            models.Index(fields=["trigger_type", "is_enabled", "next_run_at"], name="automation_rule_due_idx"),
        ]

    def __str__(self):
        return f"{self.name} <{self.scope}:{self.project_id or self.workspace_id}>"


class AutomationRun(BaseModel):
    STATUS_SUCCESS = "success"
    STATUS_NO_MATCH = "no_match"
    STATUS_SKIPPED = "skipped"
    STATUS_ERROR = "error"
    STATUS_PARTIAL = "partial"
    STATUS_CHOICES = (
        (STATUS_SUCCESS, "Success"),
        (STATUS_NO_MATCH, "No match"),
        (STATUS_SKIPPED, "Skipped"),
        (STATUS_ERROR, "Error"),
        (STATUS_PARTIAL, "Partial"),
    )

    rule = models.ForeignKey("db.AutomationRule", on_delete=models.CASCADE, related_name="runs")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="automation_runs")
    issue = models.ForeignKey(
        "db.Issue", on_delete=models.SET_NULL, related_name="automation_runs", null=True, blank=True
    )
    trigger_type = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES)
    # [{"type", "status", "message"}] in execution order
    actions = models.JSONField(default=list, blank=True)
    error = models.TextField(null=True, blank=True)
    depth = models.PositiveSmallIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(default=0)
    # {"summary", "url"}
    event = models.JSONField(default=dict, blank=True)
    # once-per-item-per-day triggers (due_date_approaching): unique per rule
    dedupe_key = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        verbose_name = "Automation Run"
        verbose_name_plural = "Automation Runs"
        db_table = "automation_runs"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["rule", "-created_at"], name="automation_run_rule_idx"),
            models.Index(fields=["workspace", "-created_at"], name="automation_run_workspace_idx"),
            models.Index(fields=["created_at"], name="automation_run_created_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "dedupe_key"],
                condition=models.Q(dedupe_key__isnull=False),
                name="automation_run_unique_dedupe_key",
            )
        ]

    def __str__(self):
        return f"{self.rule_id} {self.status} <{self.issue_id}>"
