# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugins: Django apps under ``plane/plugins/<plugin_id>/`` that add integrations (e.g. importers).

See ``README.md`` in this folder. This package is imported by the settings (``discovery``), so it must not import
Django models or anything that needs the app registry.
"""
