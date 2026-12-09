# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""God Mode endpoints that create (manifest flow), show and disconnect the
instance's GitHub App."""

# Python imports
import logging
import os
import secrets

# Django imports
from django.conf import settings
from django.core.cache import cache

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.license.api.permissions import InstanceAdminPermission
from plane.license.models import InstanceConfiguration
from plane.license.utils.encryption import encrypt_data
from plane.license.utils.instance_value import get_configuration_value
from plane.utils.cache import invalidate_cache_directly
from plane.utils.github_app import (
    APP_NAME_MAX_LENGTH,
    GITHUB_APP_KEYS,
    GitHubAppError,
    build_manifest,
    convert_manifest_code,
    default_app_name,
    is_valid_github_login,
    manifest_form_url,
)
from plane.utils.instance_config_variables.core import github_config_variables

from .base import BaseAPIView

logger = logging.getLogger("plane.api")

# The manifest code GitHub hands back is valid for one hour: keep the state as long
MANIFEST_STATE_TTL = 60 * 60
MANIFEST_STATE_CACHE_PREFIX = "github_app_manifest_state"

GITHUB_CONFIG_DEFINITIONS = {item["key"]: item for item in github_config_variables}


def _state_cache_key(state):
    return f"{MANIFEST_STATE_CACHE_PREFIX}:{state}"


def _web_url(request):
    """Origin the instance is served from (where /auth/ and /api/ live)."""
    base = settings.WEB_URL or settings.APP_BASE_URL
    if not base:
        base = f"{'https' if request.is_secure() else 'http'}://{request.get_host()}"
    return base.rstrip("/")


def _admin_url(request, path):
    """Absolute URL of a God Mode route."""
    admin_base_path = getattr(settings, "ADMIN_BASE_PATH", None)
    if not isinstance(admin_base_path, str) or not admin_base_path:
        admin_base_path = "/god-mode/"
    admin_base_path = "/" + admin_base_path.strip("/") + "/"
    origin = (settings.ADMIN_BASE_URL or _web_url(request)).rstrip("/")
    return f"{origin}{admin_base_path}{path}"


def _save_configuration(values):
    """Write GitHub configuration keys, encrypting the ones marked as secret."""
    for key, value in values.items():
        definition = GITHUB_CONFIG_DEFINITIONS[key]
        value = "" if value is None else str(value)
        is_encrypted = definition.get("is_encrypted", False)
        InstanceConfiguration.objects.update_or_create(
            key=key,
            defaults={
                "value": encrypt_data(value) if is_encrypted and value else value,
                "category": definition["category"],
                "is_encrypted": is_encrypted,
            },
        )


def _invalidate_instance_cache(request):
    invalidate_cache_directly(path="/api/instances/configurations/", user=False, request=request)
    invalidate_cache_directly(path="/api/instances/", user=False, request=request)


def _permissions_url(slug, owner, owner_type):
    if not slug:
        return ""
    if owner_type == "Organization" and owner:
        return f"https://github.com/organizations/{owner}/settings/apps/{slug}/permissions"
    return f"https://github.com/settings/apps/{slug}/permissions"


def _public_app_data():
    """What God Mode may see about the app: never the key, secrets or webhook secret."""
    app_id, slug, html_url, owner, owner_type, app_client_id, client_id = get_configuration_value([
        {"key": "GITHUB_APP_ID", "default": ""},
        {"key": "GITHUB_APP_SLUG", "default": ""},
        {"key": "GITHUB_APP_HTML_URL", "default": ""},
        {"key": "GITHUB_APP_OWNER", "default": ""},
        {"key": "GITHUB_APP_OWNER_TYPE", "default": ""},
        {"key": "GITHUB_APP_CLIENT_ID", "default": ""},
        {"key": "GITHUB_CLIENT_ID", "default": os.environ.get("GITHUB_CLIENT_ID", "")},
    ])
    return {
        "is_configured": bool(app_id),
        "app_id": app_id or "",
        "slug": slug or "",
        "html_url": html_url or "",
        "owner": owner or "",
        "owner_type": owner_type or "",
        # The app's permission settings on GitHub: "Email addresses" is turned on there
        "permissions_url": _permissions_url(slug, owner, owner_type),
        "client_id": app_client_id or "",
        "login_uses_app": bool(app_client_id) and app_client_id == client_id,
    }


class GitHubAppManifestEndpoint(BaseAPIView):
    """Build the manifest God Mode POSTs to github.com to register the app."""

    permission_classes = [InstanceAdminPermission]

    def post(self, request):
        if _public_app_data()["is_configured"]:
            return Response(
                {"error": "A GitHub App is already connected. Disconnect it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target = request.data.get("target", "user")
        if target not in ("user", "organization"):
            return Response({"error": "Invalid target."}, status=status.HTTP_400_BAD_REQUEST)

        organization = None
        if target == "organization":
            organization = str(request.data.get("organization") or "").strip()
            if not is_valid_github_login(organization):
                return Response(
                    {"error": "Enter a valid GitHub organization login."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        web_url = _web_url(request)
        name = str(request.data.get("name") or "").strip() or default_app_name(web_url)
        if len(name) > APP_NAME_MAX_LENGTH:
            return Response(
                {"error": f"The app name must have at most {APP_NAME_MAX_LENGTH} characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        manifest = build_manifest(
            name=name,
            web_url=web_url,
            admin_url=_admin_url(request, "external-applications/github"),
            public=request.data.get("public") is True,
        )

        state = secrets.token_urlsafe(32)
        cache.set(
            _state_cache_key(state),
            {"user_id": str(request.user.id), "organization": organization or ""},
            MANIFEST_STATE_TTL,
        )

        return Response(
            {"manifest": manifest, "state": state, "url": manifest_form_url(state, organization)},
            status=status.HTTP_200_OK,
        )


class GitHubAppEndpoint(BaseAPIView):
    """Show, finish creating (manifest code conversion) and disconnect the app."""

    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        return Response(_public_app_data(), status=status.HTTP_200_OK)

    def post(self, request):
        code = str(request.data.get("code") or "")
        state = str(request.data.get("state") or "")
        if not code or not state:
            return Response({"error": "Missing code or state."}, status=status.HTTP_400_BAD_REQUEST)

        cache_key = _state_cache_key(state)
        stored = cache.get(cache_key)
        if not stored or stored.get("user_id") != str(request.user.id):
            return Response(
                {"error": "This GitHub App request expired or is invalid. Start again."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # One-time state: a replayed redirect cannot store a second app
        cache.delete(cache_key)

        try:
            app = convert_manifest_code(code)
        except GitHubAppError as e:
            logger.warning("GitHub App manifest conversion failed: %s", e)
            return Response(
                {"error": "GitHub did not accept the app registration. Start again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        owner = app.get("owner") or {}
        _save_configuration({
            "GITHUB_APP_ID": app["id"],
            "GITHUB_APP_SLUG": app["slug"],
            "GITHUB_APP_HTML_URL": app.get("html_url") or f"https://github.com/apps/{app['slug']}",
            "GITHUB_APP_OWNER": owner.get("login") or stored.get("organization") or "",
            "GITHUB_APP_OWNER_TYPE": owner.get("type")
            or ("Organization" if stored.get("organization") else "User"),
            "GITHUB_APP_CLIENT_ID": app["client_id"],
            "GITHUB_APP_PRIVATE_KEY": app["pem"],
            "GITHUB_APP_WEBHOOK_SECRET": app.get("webhook_secret") or "",
            # The login uses the app's OAuth credentials; the admin still flips IS_GITHUB_ENABLED
            "GITHUB_CLIENT_ID": app["client_id"],
            "GITHUB_CLIENT_SECRET": app["client_secret"],
        })
        _invalidate_instance_cache(request)

        return Response(_public_app_data(), status=status.HTTP_201_CREATED)

    def delete(self, request):
        app_data = _public_app_data()
        values = {key: "" for key in GITHUB_APP_KEYS}
        if app_data["login_uses_app"]:
            # The login was running on the app's credentials: without them it cannot work
            values.update({"GITHUB_CLIENT_ID": "", "GITHUB_CLIENT_SECRET": "", "IS_GITHUB_ENABLED": "0"})
        _save_configuration(values)
        _invalidate_instance_cache(request)
        return Response(status=status.HTTP_204_NO_CONTENT)
