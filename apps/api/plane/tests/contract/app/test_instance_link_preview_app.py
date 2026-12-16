# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from unittest import mock

import pytest
from rest_framework.test import APIClient

from plane.license.api.views.link_preview import _safe_path, render_link_preview

URL = "/api/instances/link-preview/"
BRANDING = {
    "name": "E7 Desk",
    "tagline": "",
    "favicon_url": None,
    "logo_light_url": None,
    "logo_dark_url": None,
    "app_icon_url": None,
}


def _get(path=None, branding=None):
    with mock.patch("plane.license.api.views.link_preview.get_branding", return_value={**BRANDING, **(branding or {})}):
        params = {} if path is None else {"path": path}
        return APIClient().get(URL, params)


@pytest.mark.contract
@pytest.mark.django_db
class TestLinkPreview:
    def test_anonymous_html_with_the_brand(self, settings):
        settings.WEB_URL = "https://desk.e7.dev"
        response = _get("/e7-tecnologia/browse/ZZ-1/")
        assert response.status_code == 200
        assert response["Content-Type"].startswith("text/html")
        html = response.content.decode()
        assert "<title>E7 Desk</title>" in html
        assert '<meta property="og:title" content="E7 Desk" />' in html
        assert '<meta property="og:site_name" content="E7 Desk" />' in html
        assert '<meta property="og:url" content="https://desk.e7.dev/e7-tecnologia/browse/ZZ-1/" />' in html
        assert "Plane" not in html
        # no tagline, no image: those tags are left out instead of falling back to Plane's
        assert "og:description" not in html
        assert "og:image" not in html

    def test_tagline_and_image(self, settings):
        settings.WEB_URL = "https://desk.e7.dev"
        response = _get("/", {"tagline": "Gestão de projetos", "app_icon_url": "/api/assets/v2/static/abc/"})
        html = response.content.decode()
        assert "<title>E7 Desk | Gestão de projetos</title>" in html
        assert '<meta property="og:description" content="Gestão de projetos" />' in html
        assert '<meta property="og:image" content="https://desk.e7.dev/api/assets/v2/static/abc/" />' in html

    def test_logo_is_used_when_there_is_no_app_icon(self, settings):
        settings.WEB_URL = "https://desk.e7.dev"
        html = _get("/", {"logo_light_url": "https://cdn.example.com/logo.png"}).content.decode()
        assert '<meta property="og:image" content="https://cdn.example.com/logo.png" />' in html

    def test_everything_is_escaped(self, settings):
        settings.WEB_URL = "https://desk.e7.dev"
        evil = {"name": "<b>Evil</b>", "tagline": '"><img src=x>'}
        html = _get('/x"><script>alert(1)</script>', evil).content.decode()
        assert "<script>" not in html
        assert "<b>Evil</b>" not in html
        assert "<img src=x>" not in html
        assert "&lt;b&gt;Evil&lt;/b&gt;" in html

    @pytest.mark.parametrize(
        "raw",
        ["//evil.com/x", "https://evil.com/", "x/y", "/a\\b", "/a\nb", "/" + "a" * 3000, ""],
    )
    def test_unsafe_paths_fall_back_to_root(self, raw):
        assert _safe_path(raw) == "/"

    def test_missing_path_is_root(self, settings):
        settings.WEB_URL = "https://desk.e7.dev"
        html = _get().content.decode()
        assert '<meta property="og:url" content="https://desk.e7.dev/" />' in html

    def test_render_without_web_url_uses_given_origin(self):
        html = render_link_preview(BRANDING, "http://localhost", "/")
        assert '<link rel="canonical" href="http://localhost/" />' in html
