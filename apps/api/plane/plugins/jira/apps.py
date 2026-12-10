# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig


class JiraPluginConfig(AppConfig):
    name = "plane.plugins.jira"
    label = "plugin_jira"
    verbose_name = "Jira"
