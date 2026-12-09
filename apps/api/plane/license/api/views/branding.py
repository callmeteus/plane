# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""God Mode endpoints that upload and remove the instance branding images (favicon, logos, app icon).

Uploads reuse the asset pipeline: POST returns a presigned upload for a new FileAsset, the browser sends the file
straight to the storage, and PATCH confirms it and makes it the slot's image. The previous image is soft deleted.
"""

# Python imports
import uuid

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import FileAsset
from plane.license.api.permissions import InstanceAdminPermission
from plane.license.models import InstanceConfiguration
from plane.settings.storage import S3Storage
from plane.utils.branding import (
    BRANDING_ASSET_MAX_SIZE,
    BRANDING_SLOTS,
    SVG_TYPES,
    get_branding,
    get_branding_asset_ids,
)
from plane.utils.cache import invalidate_cache_directly
from plane.utils.path_validator import sanitize_filename

from .base import BaseAPIView


def _invalidate_instance_cache(request):
    invalidate_cache_directly(path="/api/instances/configurations/", user=False, request=request)
    invalidate_cache_directly(path="/api/instances/", user=False, request=request)


def _set_slot_asset(slot, asset_id):
    """Point the slot at ``asset_id`` ("" clears it) and soft delete the image it replaces."""
    definition = BRANDING_SLOTS[slot]
    previous_id = get_branding_asset_ids().get(slot, "")
    InstanceConfiguration.objects.update_or_create(
        key=definition["config_key"],
        defaults={"value": asset_id, "category": "BRANDING", "is_encrypted": False},
    )
    if previous_id and previous_id != asset_id:
        try:
            uuid.UUID(previous_id)
        except ValueError:
            return
        FileAsset.objects.filter(id=previous_id, entity_type=definition["entity_type"]).update(
            is_deleted=True, deleted_at=timezone.now()
        )


def _slot_or_404(slot):
    if slot not in BRANDING_SLOTS:
        return None, Response({"error": "Unknown branding image."}, status=status.HTTP_404_NOT_FOUND)
    return BRANDING_SLOTS[slot], None


class InstanceBrandingAssetEndpoint(BaseAPIView):
    """Start an upload for a branding image (POST) or remove the slot's image (DELETE)."""

    permission_classes = [InstanceAdminPermission]

    def post(self, request, slot):
        definition, error = _slot_or_404(slot)
        if error:
            return error

        name = sanitize_filename(request.data.get("name")) or "unnamed"
        file_type = str(request.data.get("type") or "").split(";")[0].strip().lower()

        if file_type in SVG_TYPES or name.lower().endswith(".svg"):
            return Response(
                {
                    "error": "SVG images are not supported: the file storage serves SVG as a download, never as an "
                    f"image, because SVG can run scripts. Upload a {definition['label']} file instead."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if file_type not in definition["types"]:
            return Response(
                {"error": f"Invalid file type. Upload a {definition['label']} file."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            size = int(request.data.get("size"))
        except (TypeError, ValueError):
            return Response({"error": "Invalid file size."}, status=status.HTTP_400_BAD_REQUEST)
        if size <= 0:
            return Response({"error": "Invalid file size."}, status=status.HTTP_400_BAD_REQUEST)
        if size > BRANDING_ASSET_MAX_SIZE:
            return Response(
                {"error": "The image is too large. Upload a file of 1 MB or less."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        asset_key = f"instance/branding/{uuid.uuid4().hex}-{name}"
        asset = FileAsset.objects.create(
            attributes={"name": name, "type": file_type, "size": size},
            asset=asset_key,
            size=size,
            user=request.user,
            created_by=request.user,
            entity_type=definition["entity_type"],
        )

        storage = S3Storage(request=request)
        # The storage itself enforces the declared type and the size limit on the upload
        presigned_url = storage.generate_presigned_post(object_name=asset_key, file_type=file_type, file_size=size)
        return Response(
            {"upload_data": presigned_url, "asset_id": str(asset.id), "asset_url": asset.asset_url},
            status=status.HTTP_200_OK,
        )

    def delete(self, request, slot):
        _, error = _slot_or_404(slot)
        if error:
            return error

        _set_slot_asset(slot, "")
        _invalidate_instance_cache(request)
        return Response(get_branding(), status=status.HTTP_200_OK)


class InstanceBrandingAssetUploadedEndpoint(BaseAPIView):
    """Confirm an uploaded branding image and make it the slot's image."""

    permission_classes = [InstanceAdminPermission]

    def patch(self, request, slot, asset_id):
        definition, error = _slot_or_404(slot)
        if error:
            return error

        asset = FileAsset.objects.filter(id=asset_id, entity_type=definition["entity_type"]).first()
        if asset is None:
            return Response({"error": "The uploaded image was not found."}, status=status.HTTP_404_NOT_FOUND)

        asset.is_uploaded = True
        asset.save(update_fields=["is_uploaded"])
        _set_slot_asset(slot, str(asset.id))
        _invalidate_instance_cache(request)
        return Response(get_branding(), status=status.HTTP_200_OK)
