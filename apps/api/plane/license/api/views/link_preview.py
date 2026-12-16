# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Branded link previews for crawlers that don't run JavaScript (Slack, WhatsApp, X, LinkedIn...).

The web app is a static SPA, so its HTML carries fixed Open Graph tags; the branding set in God Mode is only applied
by JavaScript. The proxy sends link-preview bots here instead (matched by User-Agent), and this page answers with
the instance's name, tagline and image.
"""

# Python imports
from urllib.parse import urlsplit

# Django imports
from django.conf import settings
from django.http import HttpResponse
from django.utils.html import escape

# Third party imports
from rest_framework.permissions import AllowAny

# Module imports
from plane.utils.branding import get_branding

from .base import BaseAPIView

MAX_PATH_LENGTH = 2000


def _origin(request):
    for value in (getattr(settings, "WEB_URL", None), getattr(settings, "APP_BASE_URL", None)):
        if value:
            parts = urlsplit(str(value))
            if parts.scheme in ("http", "https") and parts.netloc:
                return f"{parts.scheme}://{parts.netloc}"
    return f"{request.scheme}://{request.get_host()}"


def _safe_path(value):
    """The path of the shared link, or "/" when it isn't a plain same-site path."""
    path = str(value or "/")
    if len(path) > MAX_PATH_LENGTH or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    if any(ord(char) < 32 for char in path):
        return "/"
    return path


def _absolute(origin, url):
    if not url:
        return None
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return origin + (url if url.startswith("/") else "/" + url)


def render_link_preview(branding, origin, path):
    name = branding["name"]
    tagline = branding.get("tagline") or ""
    title = f"{name} | {tagline}" if tagline else name
    url = origin + path
    # a square icon shows as a small thumbnail ("summary"); a logo is the next best thing
    image = _absolute(origin, branding.get("app_icon_url") or branding.get("logo_light_url"))

    tags = [
        ("property", "og:type", "website"),
        ("property", "og:site_name", name),
        ("property", "og:title", title),
        ("property", "og:url", url),
        ("name", "twitter:card", "summary"),
        ("name", "twitter:title", title),
        ("name", "application-name", name),
    ]
    if tagline:
        tags += [
            ("name", "description", tagline),
            ("property", "og:description", tagline),
            ("name", "twitter:description", tagline),
        ]
    if image:
        tags += [("property", "og:image", image), ("name", "twitter:image", image)]

    meta = "\n".join(f'    <meta {attr}="{escape(key)}" content="{escape(value)}" />' for attr, key, value in tags)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "  <head>\n"
        '    <meta charset="utf-8" />\n'
        f"    <title>{escape(title)}</title>\n"
        f'    <link rel="canonical" href="{escape(url)}" />\n'
        f"{meta}\n"
        "  </head>\n"
        f'  <body><a href="{escape(url)}">{escape(title)}</a></body>\n'
        "</html>\n"
    )


class InstanceLinkPreviewEndpoint(BaseAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        html = render_link_preview(get_branding(), _origin(request), _safe_path(request.GET.get("path")))
        response = HttpResponse(html, content_type="text/html; charset=utf-8")
        # previews are re-fetched rarely; a short cache keeps renames visible soon
        response["Cache-Control"] = "public, max-age=300"
        response["X-Robots-Tag"] = "noindex"
        return response
