# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for custom image project logos.

A project logo can be an uploaded image: ``logo_props = {"in_use": "image",
"image": {"asset_id", "url"}}`` pointing at a ``PROJECT_LOGO`` asset. The upload
goes through the workspace asset endpoint (presign + confirm), is limited to
1 MB raster images, and needs a project admin when bound to a project. The
project update validates the asset, rebuilds the url, binds an unbound upload to
the project and soft-deletes the image a new logo replaces.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Project
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER, GUEST = 20, 15, 5
S3_STORAGE_PATH = "plane.app.views.asset.v2.S3Storage"
ONE_MB = 1024 * 1024


def _user(workspace, project=None, *, workspace_role, project_role=None):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=workspace, member=user, role=workspace_role)
    if project is not None:
        ProjectMemberFactory(project=project, member=user, role=project_role or workspace_role)
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _logo_asset(workspace, created_by, project=None, *, entity_type=None, is_uploaded=True):
    asset = FileAsset(
        attributes={"name": "logo.png", "type": "image/png", "size": 2048},
        asset=f"{workspace.id}/{uuid4().hex}-logo.png",
        size=2048,
        workspace=workspace,
        project=project,
        entity_type=entity_type or FileAsset.EntityTypeContext.PROJECT_LOGO,
        is_uploaded=is_uploaded,
        storage_metadata={"size": 2048},
    )
    # Outside a request BaseModel.save() clears created_by unless it is passed here
    asset.save(created_by_id=created_by.id)
    return asset


def _image_logo(asset_id, url="https://evil.example/logo.png"):
    return {"in_use": "image", "image": {"asset_id": str(asset_id), "url": url}}


def _upload(client, workspace, **data):
    payload = {"name": "logo.png", "type": "image/png", "size": 2048, "entity_type": "PROJECT_LOGO", **data}
    with patch(S3_STORAGE_PATH) as storage:
        storage.return_value.generate_presigned_post.return_value = {"url": "https://s3.example", "fields": {}}
        response = client.post(f"/api/assets/v2/workspaces/{workspace.slug}/", payload, format="json")
    return response, storage


def _project_url(workspace, project=None):
    base = f"/api/workspaces/{workspace.slug}/projects/"
    return f"{base}{project.id}/" if project else base


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="LOGO")
    ProjectMemberFactory(project=project, member=create_user, role=ADMIN)
    return project


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectLogoUpload:
    def test_project_admin_uploads_a_logo_bound_to_the_project(self, session_client, workspace, project):
        response, storage = _upload(session_client, workspace, entity_identifier=str(project.id))

        assert response.status_code == status.HTTP_200_OK, response.data
        asset = FileAsset.objects.get(id=response.data["asset_id"])
        assert asset.entity_type == FileAsset.EntityTypeContext.PROJECT_LOGO
        assert asset.project_id == project.id
        assert response.data["asset_url"] == f"/api/assets/v2/static/{asset.id}/"
        storage.return_value.generate_presigned_post.assert_called_once_with(
            object_name=asset.asset.name, file_type="image/png", file_size=2048
        )

    def test_logo_larger_than_one_megabyte_is_rejected(self, session_client, workspace, project):
        response, _ = _upload(session_client, workspace, entity_identifier=str(project.id), size=ONE_MB + 1)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not FileAsset.objects.filter(entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO).exists()

    def test_presigned_upload_is_capped_at_one_megabyte(self, session_client, workspace, project):
        response, storage = _upload(session_client, workspace, entity_identifier=str(project.id), size=ONE_MB)

        assert response.status_code == status.HTTP_200_OK
        assert storage.return_value.generate_presigned_post.call_args.kwargs["file_size"] == ONE_MB

    @pytest.mark.parametrize("mime", ["image/svg+xml", "text/html", "application/pdf"])
    def test_non_raster_types_are_rejected(self, session_client, workspace, project, mime):
        response, _ = _upload(session_client, workspace, entity_identifier=str(project.id), type=mime)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not FileAsset.objects.filter(entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO).exists()

    @pytest.mark.parametrize("project_role", [MEMBER, GUEST])
    def test_non_admins_cannot_upload_a_project_logo(self, workspace, project, project_role):
        user = _user(workspace, project, workspace_role=MEMBER, project_role=project_role)
        response, _ = _upload(_client(user), workspace, entity_identifier=str(project.id))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert not FileAsset.objects.filter(entity_type=FileAsset.EntityTypeContext.PROJECT_LOGO).exists()

    def test_logo_for_a_project_of_another_workspace_is_rejected(self, session_client, workspace):
        other = ProjectFactory(identifier="OTHER")
        response, _ = _upload(session_client, workspace, entity_identifier=str(other.id))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_member_uploads_an_unbound_logo_for_a_new_project(self, workspace):
        user = _user(workspace, workspace_role=MEMBER)
        response, _ = _upload(_client(user), workspace)

        assert response.status_code == status.HTTP_200_OK, response.data
        asset = FileAsset.objects.get(id=response.data["asset_id"])
        assert asset.project_id is None

    def test_guest_cannot_upload_an_unbound_logo(self, workspace):
        user = _user(workspace, workspace_role=GUEST)
        response, _ = _upload(_client(user), workspace)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_project_asset_endpoint_rejects_logos(self, session_client, workspace, project):
        with patch(S3_STORAGE_PATH):
            response = session_client.post(
                f"/api/assets/v2/workspaces/{workspace.slug}/projects/{project.id}/",
                {"name": "logo.png", "type": "image/png", "size": 2048, "entity_type": "PROJECT_LOGO"},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_confirm_requires_a_project_admin(self, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project, is_uploaded=False)
        member = _user(workspace, project, workspace_role=MEMBER)

        response = _client(member).patch(f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/")
        assert response.status_code == status.HTTP_403_FORBIDDEN

        with patch("plane.app.views.asset.v2.get_asset_object_metadata"):
            response = _client(create_user).patch(f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        asset.refresh_from_db()
        assert asset.is_uploaded is True

    def test_static_endpoint_serves_the_logo_inline(self, api_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        with patch(S3_STORAGE_PATH) as storage:
            storage.return_value.generate_presigned_url.return_value = "https://s3.example/logo.png"
            response = api_client.get(f"/api/assets/v2/static/{asset.id}/")

        assert response.status_code == status.HTTP_302_FOUND
        assert storage.return_value.generate_presigned_url.call_args.kwargs["disposition"] == "inline"


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectLogoProps:
    def test_update_with_an_uploaded_logo_rebuilds_the_url(self, session_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)

        response = session_client.patch(
            _project_url(workspace, project), {"logo_props": _image_logo(asset.id)}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        project.refresh_from_db()
        assert project.logo_props == {
            "in_use": "image",
            "image": {"asset_id": str(asset.id), "url": f"/api/assets/v2/static/{asset.id}/"},
        }

    def test_resaving_the_same_logo_keeps_its_image(self, session_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        url = _project_url(workspace, project)
        session_client.patch(url, {"logo_props": _image_logo(asset.id)}, format="json")

        response = session_client.patch(url, {"logo_props": _image_logo(asset.id), "name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert FileAsset.objects.filter(id=asset.id).exists()

    @pytest.mark.parametrize(
        "case",
        ["other_project", "not_uploaded", "wrong_entity_type", "other_users_unbound", "missing_id", "unknown_id"],
    )
    def test_invalid_logo_images_are_rejected(self, session_client, workspace, project, create_user, case):
        other_user = _user(workspace, workspace_role=MEMBER)
        if case == "other_project":
            other_project = ProjectFactory(workspace=workspace, identifier="OTH")
            logo = _image_logo(_logo_asset(workspace, create_user, other_project).id)
        elif case == "not_uploaded":
            logo = _image_logo(_logo_asset(workspace, create_user, project, is_uploaded=False).id)
        elif case == "wrong_entity_type":
            cover = _logo_asset(workspace, create_user, project, entity_type=FileAsset.EntityTypeContext.PROJECT_COVER)
            logo = _image_logo(cover.id)
        elif case == "other_users_unbound":
            logo = _image_logo(_logo_asset(workspace, other_user).id)
        elif case == "missing_id":
            logo = {"in_use": "image", "image": {"url": "/api/assets/v2/static/x/"}}
        else:
            logo = _image_logo(uuid4())
        previous = project.logo_props

        response = session_client.patch(_project_url(workspace, project), {"logo_props": logo}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "logo_props" in response.data
        project.refresh_from_db()
        assert project.logo_props == previous

    def test_logo_of_another_workspace_is_rejected(self, session_client, workspace, project, create_user):
        other_project = ProjectFactory(identifier="FOREIGN")
        foreign = _logo_asset(other_project.workspace, create_user, other_project)

        response = session_client.patch(
            _project_url(workspace, project), {"logo_props": _image_logo(foreign.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_project_member_cannot_set_a_logo(self, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        member = _user(workspace, project, workspace_role=MEMBER)

        response = _client(member).patch(
            _project_url(workspace, project), {"logo_props": _image_logo(asset.id)}, format="json"
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_replacing_the_image_releases_the_old_one(self, session_client, workspace, project, create_user):
        old = _logo_asset(workspace, create_user, project)
        new = _logo_asset(workspace, create_user, project)
        url = _project_url(workspace, project)
        session_client.patch(url, {"logo_props": _image_logo(old.id)}, format="json")

        response = session_client.patch(url, {"logo_props": _image_logo(new.id)}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert not FileAsset.objects.filter(id=old.id).exists()
        assert FileAsset.all_objects.get(id=old.id).is_deleted is True
        assert FileAsset.objects.filter(id=new.id).exists()

    def test_switching_to_an_emoji_releases_the_image(self, session_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        url = _project_url(workspace, project)
        session_client.patch(url, {"logo_props": _image_logo(asset.id)}, format="json")

        emoji_logo = {"in_use": "emoji", "emoji": {"value": "128640"}, "image": {"asset_id": str(asset.id)}}
        response = session_client.patch(url, {"logo_props": emoji_logo}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        project.refresh_from_db()
        assert project.logo_props == {"in_use": "emoji", "emoji": {"value": "128640"}}
        assert not FileAsset.objects.filter(id=asset.id).exists()

    def test_updating_other_fields_keeps_the_image(self, session_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        url = _project_url(workspace, project)
        session_client.patch(url, {"logo_props": _image_logo(asset.id)}, format="json")

        response = session_client.patch(url, {"description": "Changed"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        assert FileAsset.objects.filter(id=asset.id).exists()

    def test_create_binds_the_creators_unbound_upload(self, session_client, workspace, create_user):
        asset = _logo_asset(workspace, create_user)

        response = session_client.post(
            _project_url(workspace),
            {"name": "With Logo", "identifier": "WL", "logo_props": _image_logo(asset.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        project = Project.objects.get(id=response.data["id"])
        assert project.logo_props["image"] == {"asset_id": str(asset.id), "url": f"/api/assets/v2/static/{asset.id}/"}
        asset.refresh_from_db()
        assert asset.project_id == project.id

    def test_create_rejects_someone_elses_unbound_upload(self, session_client, workspace):
        other_user = _user(workspace, workspace_role=MEMBER)
        asset = _logo_asset(workspace, other_user)

        response = session_client.post(
            _project_url(workspace),
            {"name": "Stolen Logo", "identifier": "SL", "logo_props": _image_logo(asset.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Project.objects.filter(identifier="SL").exists()

    def test_deleting_the_logo_asset_resets_the_project_logo(self, session_client, workspace, project, create_user):
        asset = _logo_asset(workspace, create_user, project)
        session_client.patch(_project_url(workspace, project), {"logo_props": _image_logo(asset.id)}, format="json")

        response = session_client.delete(f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        project.refresh_from_db()
        assert project.logo_props["in_use"] == "icon"
