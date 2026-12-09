# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for instance branding.

The public instance config exposes ``branding`` (name, tagline and one URL per image slot). Instance admins set the
name and tagline through the instance configuration endpoint and upload each image through
POST /api/instances/branding/<slot>/ (presigned upload) + PATCH /api/instances/branding/<slot>/<asset_id>/ (confirm),
and remove it with DELETE /api/instances/branding/<slot>/.
"""

import uuid
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, User
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration
from plane.utils.instance_config_variables.branding import branding_config_variables

DEFAULT_BRANDING = {
    "name": "Plane",
    "tagline": "",
    "favicon_url": None,
    "logo_light_url": None,
    "logo_dark_url": None,
    "app_icon_url": None,
}

PNG_UPLOAD = {"name": "icon.png", "type": "image/png", "size": 2048}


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


@pytest.fixture
def branding_keys(db):
    """The rows configure_instance creates on startup."""
    for item in branding_config_variables:
        InstanceConfiguration.objects.update_or_create(
            key=item["key"],
            defaults={"value": "Plane" if item["key"] == "BRAND_NAME" else "", "category": "BRANDING"},
        )


@pytest.fixture
def admin_client(instance, create_user):
    InstanceAdmin.objects.create(user=create_user, instance=instance, role=20)
    client = APIClient()
    client.force_authenticate(user=create_user)
    return client


@pytest.fixture
def member_client(instance):
    user = User.objects.create(email="member@plane.so", username="member", first_name="Mem", last_name="Ber")
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def storage():
    with mock.patch("plane.license.api.views.branding.S3Storage") as storage_class:
        storage_class.return_value.generate_presigned_post.return_value = {
            "url": "https://storage.example/bucket",
            "fields": {"key": "k"},
        }
        yield storage_class.return_value


def _branding(client=None):
    cache.clear()
    response = (client or APIClient()).get("/api/instances/")
    assert response.status_code == status.HTTP_200_OK
    return response.data["config"]["branding"]


def _value(key):
    row = InstanceConfiguration.objects.filter(key=key).first()
    return row.value if row else None


def _upload(client, slot, payload=PNG_UPLOAD):
    response = client.post(f"/api/instances/branding/{slot}/", payload, format="json")
    assert response.status_code == status.HTTP_200_OK, response.data
    asset_id = response.data["asset_id"]
    confirm = client.patch(f"/api/instances/branding/{slot}/{asset_id}/", {}, format="json")
    assert confirm.status_code == status.HTTP_200_OK, confirm.data
    return asset_id, confirm.data


@pytest.mark.contract
class TestPublicBranding:
    @pytest.mark.django_db
    def test_defaults_without_rows(self, instance):
        assert _branding() == DEFAULT_BRANDING

    @pytest.mark.django_db
    def test_defaults_with_seeded_rows(self, instance, branding_keys):
        assert _branding() == DEFAULT_BRANDING

    @pytest.mark.django_db
    def test_name_and_tagline_set_through_configurations(self, admin_client, branding_keys):
        response = admin_client.patch(
            "/api/instances/configurations/",
            {"BRAND_NAME": "  E7 Desk ", "BRAND_TAGLINE": "Work, tracked"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        branding = _branding()
        assert branding["name"] == "E7 Desk"
        assert branding["tagline"] == "Work, tracked"

    @pytest.mark.django_db
    def test_blank_name_falls_back_to_plane(self, admin_client, branding_keys):
        admin_client.patch("/api/instances/configurations/", {"BRAND_NAME": "   "}, format="json")

        assert _branding()["name"] == "Plane"

    @pytest.mark.django_db
    def test_long_values_are_cut(self, admin_client, branding_keys):
        admin_client.patch(
            "/api/instances/configurations/", {"BRAND_NAME": "N" * 200, "BRAND_TAGLINE": "T" * 400}, format="json"
        )

        branding = _branding()
        assert branding["name"] == "N" * 64
        assert branding["tagline"] == "T" * 160

    @pytest.mark.django_db
    def test_key_pointing_at_another_asset_is_ignored(self, instance, branding_keys, workspace, create_user):
        logo = FileAsset.objects.create(
            attributes={"name": "logo.png", "type": "image/png"},
            asset="ws/logo.png",
            workspace=workspace,
            entity_type=FileAsset.EntityTypeContext.WORKSPACE_LOGO,
            is_uploaded=True,
        )
        InstanceConfiguration.objects.filter(key="BRAND_FAVICON_ASSET").update(value=str(logo.id))
        InstanceConfiguration.objects.filter(key="BRAND_LOGO_DARK_ASSET").update(value="not-a-uuid")

        assert _branding() == DEFAULT_BRANDING


@pytest.mark.contract
class TestBrandingUpload:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "slot, entity_type, payload",
        [
            ("favicon", "INSTANCE_FAVICON", {"name": "favicon.ico", "type": "image/x-icon", "size": 1024}),
            ("favicon", "INSTANCE_FAVICON", PNG_UPLOAD),
            ("logo_light", "INSTANCE_LOGO_LIGHT", {"name": "logo.webp", "type": "image/webp", "size": 4096}),
            ("logo_dark", "INSTANCE_LOGO_DARK", {"name": "logo.jpg", "type": "image/jpeg", "size": 4096}),
            ("app_icon", "INSTANCE_APP_ICON", PNG_UPLOAD),
        ],
    )
    def test_upload_sets_the_slot(self, admin_client, branding_keys, storage, slot, entity_type, payload):
        asset_id, branding = _upload(admin_client, slot, payload)

        asset = FileAsset.objects.get(id=asset_id)
        assert asset.entity_type == entity_type
        assert asset.is_uploaded is True
        assert asset.workspace_id is None
        assert asset.attributes["type"] == payload["type"]
        # The storage enforces the declared type and size on the upload
        storage.generate_presigned_post.assert_called_once_with(
            object_name=asset.asset.name, file_type=payload["type"], file_size=payload["size"]
        )

        expected_url = f"/api/assets/v2/static/{asset_id}/"
        assert branding[f"{slot}_url"] == expected_url
        assert _branding()[f"{slot}_url"] == expected_url
        assert _value(f"BRAND_{slot.upper()}_ASSET") == asset_id

    @pytest.mark.django_db
    def test_upload_works_before_the_rows_exist(self, admin_client, storage):
        asset_id, _ = _upload(admin_client, "favicon")

        assert _branding()["favicon_url"] == f"/api/assets/v2/static/{asset_id}/"

    @pytest.mark.django_db
    def test_unconfirmed_upload_is_not_used(self, admin_client, branding_keys, storage):
        response = admin_client.post("/api/instances/branding/favicon/", PNG_UPLOAD, format="json")
        assert response.status_code == status.HTTP_200_OK

        assert _branding()["favicon_url"] is None

    @pytest.mark.django_db
    def test_replacing_soft_deletes_the_previous_image(self, admin_client, branding_keys, storage):
        first_id, _ = _upload(admin_client, "logo_light")
        second_id, branding = _upload(admin_client, "logo_light")

        assert branding["logo_light_url"] == f"/api/assets/v2/static/{second_id}/"
        assert not FileAsset.objects.filter(id=first_id).exists()
        assert FileAsset.all_objects.get(id=first_id).is_deleted is True

    @pytest.mark.django_db
    def test_remove_falls_back_to_default(self, admin_client, branding_keys, storage):
        asset_id, _ = _upload(admin_client, "logo_dark")

        response = admin_client.delete("/api/instances/branding/logo_dark/")

        assert response.status_code == status.HTTP_200_OK
        assert response.data["logo_dark_url"] is None
        assert _branding()["logo_dark_url"] is None
        assert _value("BRAND_LOGO_DARK_ASSET") == ""
        assert FileAsset.all_objects.get(id=asset_id).is_deleted is True

    @pytest.mark.django_db
    def test_confirm_rejects_an_asset_of_another_slot(self, admin_client, branding_keys, storage):
        response = admin_client.post("/api/instances/branding/favicon/", PNG_UPLOAD, format="json")
        asset_id = response.data["asset_id"]

        confirm = admin_client.patch(f"/api/instances/branding/app_icon/{asset_id}/", {}, format="json")

        assert confirm.status_code == status.HTTP_404_NOT_FOUND
        assert _value("BRAND_APP_ICON_ASSET") == ""


@pytest.mark.contract
class TestBrandingUploadValidation:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "payload",
        [
            {"name": "logo.svg", "type": "image/svg+xml", "size": 1024},
            {"name": "logo.svg", "type": "", "size": 1024},
        ],
        ids=["svg_type", "svg_name"],
    )
    def test_svg_is_rejected_with_the_reason(self, admin_client, storage, payload):
        response = admin_client.post("/api/instances/branding/logo_light/", payload, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "SVG" in response.data["error"]
        assert not FileAsset.objects.exists()

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "slot, payload",
        [
            ("favicon", {"name": "a.html", "type": "text/html", "size": 10}),
            ("favicon", {"name": "a.jpg", "type": "image/jpeg", "size": 10}),
            ("app_icon", {"name": "a.ico", "type": "image/x-icon", "size": 10}),
            ("logo_light", {"name": "a.ico", "type": "image/x-icon", "size": 10}),
            ("logo_light", {"name": "a.png", "size": 10}),
        ],
    )
    def test_wrong_type_is_rejected(self, admin_client, storage, slot, payload):
        response = admin_client.post(f"/api/instances/branding/{slot}/", payload, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Invalid file type" in response.data["error"]
        assert not FileAsset.objects.exists()

    @pytest.mark.django_db
    @pytest.mark.parametrize("size", [1024 * 1024 + 1, 0, -5, "big", None])
    def test_bad_size_is_rejected(self, admin_client, storage, size):
        payload = {"name": "a.png", "type": "image/png"}
        if size is not None:
            payload["size"] = size

        response = admin_client.post("/api/instances/branding/favicon/", payload, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not FileAsset.objects.exists()

    @pytest.mark.django_db
    def test_one_megabyte_is_accepted(self, admin_client, storage):
        payload = {"name": "a.png", "type": "image/png", "size": 1024 * 1024}

        response = admin_client.post("/api/instances/branding/favicon/", payload, format="json")

        assert response.status_code == status.HTTP_200_OK

    @pytest.mark.django_db
    def test_unknown_slot(self, admin_client, storage):
        assert admin_client.post("/api/instances/branding/banner/", PNG_UPLOAD, format="json").status_code == 404
        assert admin_client.delete("/api/instances/branding/banner/").status_code == 404


@pytest.mark.contract
class TestBrandingPermissions:
    @pytest.mark.django_db
    def test_non_admin_is_forbidden(self, admin_client, member_client, branding_keys, storage):
        asset_id, _ = _upload(admin_client, "favicon")

        assert member_client.post("/api/instances/branding/favicon/", PNG_UPLOAD, format="json").status_code == 403
        assert member_client.patch(f"/api/instances/branding/favicon/{asset_id}/", {}, format="json").status_code == 403
        assert member_client.delete("/api/instances/branding/favicon/").status_code == 403
        assert (
            member_client.patch("/api/instances/configurations/", {"BRAND_NAME": "Hijacked"}, format="json").status_code
            == 403
        )

        branding = _branding()
        assert branding["favicon_url"] == f"/api/assets/v2/static/{asset_id}/"
        assert branding["name"] == "Plane"

    @pytest.mark.django_db
    def test_anonymous_is_rejected(self, instance, storage):
        client = APIClient()

        assert client.post("/api/instances/branding/favicon/", PNG_UPLOAD, format="json").status_code in (401, 403)
        assert client.delete("/api/instances/branding/favicon/").status_code in (401, 403)

    @pytest.mark.django_db
    def test_workspace_upload_cannot_create_instance_assets(self, session_client, workspace):
        with mock.patch("plane.app.views.asset.v2.S3Storage"):
            response = session_client.post(
                f"/api/assets/v2/workspaces/{workspace.slug}/",
                {**PNG_UPLOAD, "entity_type": "INSTANCE_FAVICON"},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not FileAsset.objects.filter(entity_type="INSTANCE_FAVICON").exists()


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("claimed_type", ["image/png", "image/x-icon"])
def test_branding_image_is_served_inline(instance, claimed_type):
    asset = FileAsset.objects.create(
        attributes={"name": "favicon", "type": claimed_type, "size": 10},
        asset="instance/branding/favicon",
        size=10,
        entity_type=FileAsset.EntityTypeContext.INSTANCE_FAVICON,
        is_uploaded=True,
    )

    with mock.patch("plane.settings.storage.boto3") as mock_boto3:
        s3_client = mock_boto3.client.return_value
        s3_client.generate_presigned_url.return_value = "https://signed.example/favicon"
        response = APIClient().get(f"/api/assets/v2/static/{asset.id}/")

    assert response.status_code == 302
    params = s3_client.generate_presigned_url.call_args.kwargs["Params"]
    assert params["ResponseContentDisposition"].split(";")[0] == "inline"
    assert params["ResponseContentType"] == claimed_type
