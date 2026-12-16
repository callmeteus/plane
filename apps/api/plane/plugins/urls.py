# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin URLs, mounted under ``/api/`` (see ``plane/urls.py`` and ``plane.plugins.views``)."""

from django.urls import path

from plane.plugins.views import (
    InstancePluginDetailEndpoint,
    InstancePluginEndpoint,
    InstancePluginWorkspacesEndpoint,
    ProjectPluginEndpoint,
    ProjectPluginLinkEndpoint,
    ProjectPluginRunsEndpoint,
    ProjectPluginStatusesEndpoint,
    ProjectPluginSyncEndpoint,
    WorkspacePluginDetailEndpoint,
    WorkspacePluginEndpoint,
    WorkspacePluginOptionsEndpoint,
    WorkspacePluginTestEndpoint,
)

WORKSPACE = "workspaces/<str:slug>/plugins/"
PROJECT = "workspaces/<str:slug>/projects/<uuid:project_id>/plugins/"
PLUGIN_ID = "<str:plugin_id>"

urlpatterns = [
    path("instances/plugins/", InstancePluginEndpoint.as_view(), name="instance-plugins"),
    path(f"instances/plugins/{PLUGIN_ID}/", InstancePluginDetailEndpoint.as_view(), name="instance-plugin"),
    path(
        f"instances/plugins/{PLUGIN_ID}/workspaces/",
        InstancePluginWorkspacesEndpoint.as_view(),
        name="instance-plugin-workspaces",
    ),
    path(WORKSPACE, WorkspacePluginEndpoint.as_view(), name="workspace-plugins"),
    path(f"{WORKSPACE}{PLUGIN_ID}/", WorkspacePluginDetailEndpoint.as_view(), name="workspace-plugin"),
    path(f"{WORKSPACE}{PLUGIN_ID}/test/", WorkspacePluginTestEndpoint.as_view(), name="workspace-plugin-test"),
    path(
        f"{WORKSPACE}{PLUGIN_ID}/options/<str:source>/",
        WorkspacePluginOptionsEndpoint.as_view(),
        name="workspace-plugin-options",
    ),
    path(PROJECT, ProjectPluginEndpoint.as_view(), name="project-plugins"),
    path(f"{PROJECT}{PLUGIN_ID}/", ProjectPluginLinkEndpoint.as_view(), name="project-plugin-link"),
    path(f"{PROJECT}{PLUGIN_ID}/statuses/", ProjectPluginStatusesEndpoint.as_view(), name="project-plugin-statuses"),
    path(f"{PROJECT}{PLUGIN_ID}/sync/", ProjectPluginSyncEndpoint.as_view(), name="project-plugin-sync"),
    path(f"{PROJECT}{PLUGIN_ID}/runs/", ProjectPluginRunsEndpoint.as_view(), name="project-plugin-runs"),
]
