# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os

# Instance branding, set in God Mode → Branding. The name and tagline are free text; each image slot keeps the id of
# an uploaded FileAsset (empty = the Plane default). BRAND_NAME and BRAND_TAGLINE seed from the environment so a new
# instance can start with its own name.
branding_config_variables = [
    {
        "key": "BRAND_NAME",
        "value": os.environ.get("BRAND_NAME", "Plane"),
        "category": "BRANDING",
        "is_encrypted": False,
    },
    {
        "key": "BRAND_TAGLINE",
        "value": os.environ.get("BRAND_TAGLINE", ""),
        "category": "BRANDING",
        "is_encrypted": False,
    },
    {
        "key": "BRAND_FAVICON_ASSET",
        "value": "",
        "category": "BRANDING",
        "is_encrypted": False,
    },
    {
        "key": "BRAND_LOGO_LIGHT_ASSET",
        "value": "",
        "category": "BRANDING",
        "is_encrypted": False,
    },
    {
        "key": "BRAND_LOGO_DARK_ASSET",
        "value": "",
        "category": "BRANDING",
        "is_encrypted": False,
    },
    {
        "key": "BRAND_APP_ICON_ASSET",
        "value": "",
        "category": "BRANDING",
        "is_encrypted": False,
    },
]
