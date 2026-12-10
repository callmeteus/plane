# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.apps import AppConfig


class ExamplePluginConfig(AppConfig):
    name = "plane.plugins.example"
    label = "plugin_example"
    verbose_name = "Example plugin"
