# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Instance branding: the product name, tagline and images shown by the web, space and admin apps.

The name and tagline live in the BRAND_NAME and BRAND_TAGLINE instance configuration keys. Each image slot keeps the
id of a FileAsset uploaded from God Mode in its own key; the asset is served by the public static asset endpoint.
"""

# Python imports
import uuid

# Module imports
from plane.db.models import FileAsset
from plane.license.utils.instance_value import get_configuration_value

DEFAULT_BRAND_NAME = "Plane"
BRAND_NAME_MAX_LENGTH = 64
BRAND_TAGLINE_MAX_LENGTH = 160

# Uploads are small images: favicons, logos and the home-screen icon
BRANDING_ASSET_MAX_SIZE = 1024 * 1024

PNG = "image/png"
JPEG = ("image/jpeg", "image/jpg")
WEBP = "image/webp"
GIF = "image/gif"
ICO = ("image/x-icon", "image/vnd.microsoft.icon")

# SVG can carry scripts, so the asset storage serves it as a download, never inline: it cannot be a logo or icon.
SVG_TYPES = ("image/svg+xml",)

BRANDING_SLOTS = {
    "favicon": {
        "config_key": "BRAND_FAVICON_ASSET",
        "entity_type": FileAsset.EntityTypeContext.INSTANCE_FAVICON,
        "types": (PNG, *ICO),
        "label": "PNG or ICO",
    },
    "logo_light": {
        "config_key": "BRAND_LOGO_LIGHT_ASSET",
        "entity_type": FileAsset.EntityTypeContext.INSTANCE_LOGO_LIGHT,
        "types": (PNG, *JPEG, WEBP, GIF),
        "label": "PNG, JPEG, WebP or GIF",
    },
    "logo_dark": {
        "config_key": "BRAND_LOGO_DARK_ASSET",
        "entity_type": FileAsset.EntityTypeContext.INSTANCE_LOGO_DARK,
        "types": (PNG, *JPEG, WEBP, GIF),
        "label": "PNG, JPEG, WebP or GIF",
    },
    "app_icon": {
        "config_key": "BRAND_APP_ICON_ASSET",
        "entity_type": FileAsset.EntityTypeContext.INSTANCE_APP_ICON,
        "types": (PNG,),
        "label": "PNG",
    },
}


def _is_uuid(value):
    try:
        uuid.UUID(str(value))
    except (TypeError, ValueError):
        return False
    return True


def get_branding_asset_ids():
    """Asset id stored for each slot ("" when unset)."""
    values = get_configuration_value([{"key": slot["config_key"], "default": ""} for slot in BRANDING_SLOTS.values()])
    return {name: str(value or "").strip() for name, value in zip(BRANDING_SLOTS.keys(), values)}


def get_branding():
    """Public branding: name, tagline and the URL of each image (None when unset)."""
    name, tagline = get_configuration_value(
        [
            {"key": "BRAND_NAME", "default": DEFAULT_BRAND_NAME},
            {"key": "BRAND_TAGLINE", "default": ""},
        ]
    )
    name = str(name or "").strip()[:BRAND_NAME_MAX_LENGTH] or DEFAULT_BRAND_NAME
    tagline = str(tagline or "").strip()[:BRAND_TAGLINE_MAX_LENGTH]

    asset_ids = {slot: asset_id for slot, asset_id in get_branding_asset_ids().items() if _is_uuid(asset_id)}
    # Only an uploaded asset of the slot's own type counts: a key pointing anywhere else is ignored
    assets = {
        str(asset.id): asset
        for asset in FileAsset.objects.filter(
            id__in=list(asset_ids.values()),
            entity_type__in=FileAsset.INSTANCE_ENTITY_TYPES,
            is_uploaded=True,
        )
    }

    data = {"name": name, "tagline": tagline}
    for slot, definition in BRANDING_SLOTS.items():
        asset = assets.get(asset_ids.get(slot, ""))
        data[f"{slot}_url"] = (
            asset.asset_url if asset is not None and asset.entity_type == definition["entity_type"] else None
        )
    return data
