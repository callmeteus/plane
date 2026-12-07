# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the SHOW_PLANE_GITHUB_LINKS instance setting.

The public instance config exposes ``show_plane_github_links``: off unless an instance admin turns it on, so the
app hides the "Star us on GitHub" button and the links to Plane's GitHub repository by default.
"""

import uuid

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status

from plane.license.models import Instance, InstanceConfiguration


@pytest.fixture
def instance(db):
    instance, _ = Instance.objects.update_or_create(
        id=uuid.uuid4(),
        defaults={
            "instance_name": "Test Instance",
            "instance_id": str(uuid.uuid4()),
            "current_version": "1.0.0",
            "last_checked_at": timezone.now(),
            "is_setup_done": True,
        },
    )
    return instance


def _config(api_client):
    cache.clear()
    response = api_client.get("/api/instances/")
    assert response.status_code == status.HTTP_200_OK
    return response.data["config"]


@pytest.mark.contract
class TestPlaneGithubLinksSetting:
    @pytest.mark.django_db
    def test_hidden_by_default(self, api_client, instance):
        assert _config(api_client)["show_plane_github_links"] is False

    @pytest.mark.django_db
    def test_shown_when_turned_on(self, api_client, instance):
        InstanceConfiguration.objects.update_or_create(
            key="SHOW_PLANE_GITHUB_LINKS", defaults={"value": "1", "category": "GENERAL", "is_encrypted": False}
        )

        assert _config(api_client)["show_plane_github_links"] is True
