# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Custom image logos for projects.

A project's ``logo_props`` normally holds an emoji or an icon. With
``in_use == "image"`` it points at an uploaded ``FileAsset`` of entity type
``PROJECT_LOGO``::

    {"in_use": "image", "image": {"asset_id": "<uuid>", "url": "/api/assets/v2/static/<uuid>/"}}

The ``url`` is always rebuilt server side from the asset, so clients cannot point
a logo at an arbitrary address.
"""

# Python imports
import uuid

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import FileAsset

# Largest image accepted as a project logo
PROJECT_LOGO_SIZE_LIMIT = 1024 * 1024

# What a project logo falls back to when its image goes away
DEFAULT_PROJECT_LOGO_PROPS = {"in_use": "icon", "icon": {"name": "home", "color": "#6d7b8a"}}


def get_logo_image_asset_id(logo_props):
    """The asset id of a logo that uses an uploaded image, or None."""
    if not isinstance(logo_props, dict) or logo_props.get("in_use") != "image":
        return None
    image = logo_props.get("image")
    if not isinstance(image, dict):
        return None
    asset_id = image.get("asset_id")
    try:
        return str(uuid.UUID(str(asset_id)))
    except (TypeError, ValueError, AttributeError):
        return None


def release_project_logo_asset(asset_id, project_id):
    """Soft-delete a project logo image that the project no longer uses."""
    if not asset_id:
        return
    FileAsset.objects.filter(
        id=asset_id,
        project_id=project_id,
        entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO,
    ).update(is_deleted=True, deleted_at=timezone.now())
