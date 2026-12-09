# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views.automation.base import (
    AutomationCatalogEndpoint,
    ProjectAutomationRuleDetailEndpoint,
    ProjectAutomationRuleDuplicateEndpoint,
    ProjectAutomationRuleEndpoint,
    ProjectAutomationRuleReorderEndpoint,
    ProjectAutomationRunEndpoint,
    WorkItemManualAutomationEndpoint,
    WorkItemManualAutomationRunEndpoint,
    WorkspaceAutomationRuleDetailEndpoint,
    WorkspaceAutomationRuleDuplicateEndpoint,
    WorkspaceAutomationRuleEndpoint,
    WorkspaceAutomationRuleReorderEndpoint,
    WorkspaceAutomationRunEndpoint,
)

PROJECT_BASE = "workspaces/<str:slug>/projects/<uuid:project_id>/automations/"
WORKSPACE_BASE = "workspaces/<str:slug>/automations/"

urlpatterns = [
    # catalog
    path(f"{WORKSPACE_BASE}catalog/", AutomationCatalogEndpoint.as_view(), name="automation-catalog"),
    # project rules
    path(PROJECT_BASE, ProjectAutomationRuleEndpoint.as_view(), name="project-automations"),
    path(f"{PROJECT_BASE}reorder/", ProjectAutomationRuleReorderEndpoint.as_view(), name="project-automations-reorder"),
    path(f"{PROJECT_BASE}runs/", ProjectAutomationRunEndpoint.as_view(), name="project-automation-runs"),
    path(f"{PROJECT_BASE}<uuid:pk>/", ProjectAutomationRuleDetailEndpoint.as_view(), name="project-automation"),
    path(
        f"{PROJECT_BASE}<uuid:pk>/duplicate/",
        ProjectAutomationRuleDuplicateEndpoint.as_view(),
        name="project-automation-duplicate",
    ),
    path(f"{PROJECT_BASE}<uuid:pk>/runs/", ProjectAutomationRunEndpoint.as_view(), name="project-automation-rule-runs"),
    # workspace rules
    path(WORKSPACE_BASE, WorkspaceAutomationRuleEndpoint.as_view(), name="workspace-automations"),
    path(
        f"{WORKSPACE_BASE}reorder/",
        WorkspaceAutomationRuleReorderEndpoint.as_view(),
        name="workspace-automations-reorder",
    ),
    path(f"{WORKSPACE_BASE}runs/", WorkspaceAutomationRunEndpoint.as_view(), name="workspace-automation-runs"),
    path(f"{WORKSPACE_BASE}<uuid:pk>/", WorkspaceAutomationRuleDetailEndpoint.as_view(), name="workspace-automation"),
    path(
        f"{WORKSPACE_BASE}<uuid:pk>/duplicate/",
        WorkspaceAutomationRuleDuplicateEndpoint.as_view(),
        name="workspace-automation-duplicate",
    ),
    path(
        f"{WORKSPACE_BASE}<uuid:pk>/runs/",
        WorkspaceAutomationRunEndpoint.as_view(),
        name="workspace-automation-rule-runs",
    ),
    # manual runs on a work item
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/automations/manual/",
        WorkItemManualAutomationEndpoint.as_view(),
        name="work-item-manual-automations",
    ),
    path(
        "workspaces/<str:slug>/projects/<uuid:project_id>/issues/<uuid:issue_id>/automations/manual/<uuid:rule_id>/run/",
        WorkItemManualAutomationRunEndpoint.as_view(),
        name="work-item-manual-automation-run",
    ),
]
