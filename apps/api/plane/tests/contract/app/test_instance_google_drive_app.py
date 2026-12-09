# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the Google Drive Picker instance settings.

The public instance config exposes ``is_google_drive_enabled`` and, only while it is on, the values the browser needs
to open the Google Picker: the API key, the app id (Google Cloud project number) and the OAuth client id shared with
Google login. Drive is on only when the switch is on and all three values are set; it does not depend on the Google
login switch.
"""

import uuid

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status

from plane.license.models import Instance, InstanceConfiguration

DRIVE_VALUE_KEYS = ("google_drive_api_key", "google_drive_app_id", "google_drive_client_id")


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


def _set(key, value):
    InstanceConfiguration.objects.update_or_create(
        key=key, defaults={"value": value, "category": "GOOGLE", "is_encrypted": False}
    )


def _configure_drive(
    enabled="1", api_key="browser-api-key", app_id="123456789012", client_id="client.apps.googleusercontent.com"
):
    _set("IS_GOOGLE_DRIVE_ENABLED", enabled)
    _set("GOOGLE_DRIVE_API_KEY", api_key)
    _set("GOOGLE_DRIVE_APP_ID", app_id)
    _set("GOOGLE_CLIENT_ID", client_id)


def _config(api_client):
    cache.clear()
    response = api_client.get("/api/instances/")
    assert response.status_code == status.HTTP_200_OK
    return response.data["config"]


@pytest.mark.contract
class TestGoogleDriveSetting:
    @pytest.mark.django_db
    def test_off_by_default(self, api_client, instance):
        config = _config(api_client)

        assert config["is_google_drive_enabled"] is False
        for key in DRIVE_VALUE_KEYS:
            assert key not in config

    @pytest.mark.django_db
    def test_on_when_switched_on_and_configured(self, api_client, instance):
        _configure_drive()
        _set("IS_GOOGLE_ENABLED", "0")

        config = _config(api_client)

        # Independent from Google login: login stays off while Drive is on.
        assert config["is_google_enabled"] is False
        assert config["is_google_drive_enabled"] is True
        assert config["google_drive_api_key"] == "browser-api-key"
        assert config["google_drive_app_id"] == "123456789012"
        assert config["google_drive_client_id"] == "client.apps.googleusercontent.com"

    @pytest.mark.django_db
    def test_off_when_switched_off(self, api_client, instance):
        _configure_drive(enabled="0")

        config = _config(api_client)

        assert config["is_google_drive_enabled"] is False
        for key in DRIVE_VALUE_KEYS:
            assert key not in config

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "missing",
        [{"api_key": ""}, {"app_id": ""}, {"client_id": ""}, {"api_key": "   "}],
        ids=["api_key", "app_id", "client_id", "blank_api_key"],
    )
    def test_off_when_a_value_is_missing(self, api_client, instance, missing):
        _configure_drive(**missing)

        config = _config(api_client)

        assert config["is_google_drive_enabled"] is False
        for key in DRIVE_VALUE_KEYS:
            assert key not in config
