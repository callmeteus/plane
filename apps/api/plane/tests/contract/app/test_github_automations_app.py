# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the project GitHub automations API (Project settings → Automations → GitHub).

Project admins (and workspace admins who are members of the project) write; project members read; guests and
non-members get 403. States must belong to the project.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import ProjectGitHubAutomation, State, WorkspaceGitHubInstallation
from plane.tests.factories import ProjectFactory, ProjectMemberFactory, UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER, GUEST = 20, 15, 5


def _url(slug, project_id, suffix=""):
    return f"/api/workspaces/{slug}/projects/{project_id}/github-automations/{suffix}"


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _client_for(workspace, project, *, workspace_role, project_role=None):
    user = UserFactory()
    WorkspaceMemberFactory(workspace=workspace, member=user, role=workspace_role)
    if project_role is not None:
        ProjectMemberFactory(project=project, member=user, role=project_role)
    return _client(user)


@pytest.fixture
def project(db, workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="GA")
    ProjectMemberFactory(project=project, member=create_user, role=ADMIN)
    return project


@pytest.fixture
def states(project):
    return {
        "todo": State.objects.create(name="Todo", color="#000", group="unstarted", project=project),
        "progress": State.objects.create(name="In Progress", color="#000", group="started", project=project),
        "done": State.objects.create(name="Done", color="#000", group="completed", project=project),
    }


@pytest.fixture
def admin_client(session_client):
    return session_client


def _create(client, workspace, project, **data):
    return client.post(_url(workspace.slug, project.id), data, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestCrud:
    def test_admin_creates_lists_updates_and_deletes(self, admin_client, workspace, project, states):
        response = _create(
            admin_client,
            workspace,
            project,
            name="PR merged",
            trigger="pull_request_merged",
            to_state_id=str(states["done"].id),
            from_state_groups=["unstarted", "started", "started"],
            from_state_ids=[str(states["todo"].id)],
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        rule_id = response.data["id"]
        assert response.data["from_state_groups"] == ["unstarted", "started"]
        assert response.data["from_state_ids"] == [str(states["todo"].id)]
        assert response.data["is_enabled"] is True

        second = _create(
            admin_client, workspace, project, trigger="pull_request_opened", to_state_id=str(states["progress"].id)
        )
        assert second.status_code == status.HTTP_201_CREATED, second.data
        # new rules go last
        assert second.data["sort_order"] > response.data["sort_order"]

        listing = admin_client.get(_url(workspace.slug, project.id))
        assert listing.status_code == status.HTTP_200_OK
        assert listing.data["is_connected"] is False
        assert [rule["id"] for rule in listing.data["automations"]] == [rule_id, second.data["id"]]

        patched = admin_client.patch(
            _url(workspace.slug, project.id, f"{rule_id}/"), {"is_enabled": False, "from_state_ids": []}, format="json"
        )
        assert patched.status_code == status.HTTP_200_OK, patched.data
        assert (patched.data["is_enabled"], patched.data["from_state_ids"]) == (False, [])

        deleted = admin_client.delete(_url(workspace.slug, project.id, f"{rule_id}/"))
        assert deleted.status_code == status.HTTP_204_NO_CONTENT
        assert not ProjectGitHubAutomation.all_objects.filter(pk=rule_id).exists()

    def test_reorder(self, admin_client, workspace, project, states):
        ids = [
            _create(admin_client, workspace, project, trigger="pull_request_opened", to_state_id=str(state.id)).data[
                "id"
            ]
            for state in states.values()
        ]
        response = admin_client.post(_url(workspace.slug, project.id, "reorder/"), {"ids": ids[::-1]}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        assert [rule["id"] for rule in response.data] == ids[::-1]

        # every rule, exactly once
        for bad in (ids[:2], [*ids, ids[0]], [*ids[:2], "not-a-rule"], "nope"):
            response = admin_client.post(_url(workspace.slug, project.id, "reorder/"), {"ids": bad}, format="json")
            assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_is_connected_reflects_the_workspace_installation(self, admin_client, workspace, project):
        WorkspaceGitHubInstallation.objects.create(workspace=workspace, installation_id=1, account_login="acme")
        assert admin_client.get(_url(workspace.slug, project.id)).data["is_connected"] is True


@pytest.mark.contract
@pytest.mark.django_db
class TestValidation:
    def test_states_of_another_project_are_rejected(self, admin_client, workspace, project, states):
        other = ProjectFactory(workspace=workspace, identifier="OT")
        foreign = State.objects.create(name="Done", color="#000", group="completed", project=other)

        response = _create(admin_client, workspace, project, trigger="pull_request_merged", to_state_id=str(foreign.id))
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "to_state_id" in response.data

        response = _create(
            admin_client,
            workspace,
            project,
            trigger="pull_request_merged",
            to_state_id=str(states["done"].id),
            from_state_ids=[str(foreign.id)],
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "from_state_ids" in response.data

        rule = ProjectGitHubAutomation.objects.create(
            project=project, trigger="pull_request_merged", to_state=states["done"]
        )
        response = admin_client.patch(
            _url(workspace.slug, project.id, f"{rule.id}/"), {"to_state_id": str(foreign.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        rule.refresh_from_db()
        assert rule.to_state_id == states["done"].id

    @pytest.mark.parametrize(
        "data",
        [
            {"trigger": "issue_opened"},
            {"trigger": "pull_request_merged", "from_state_groups": ["doing"]},
            {"trigger": "pull_request_merged", "to_state_id": None},
            {"trigger": "pull_request_merged", "from_state_ids": ["not-a-uuid"]},
        ],
    )
    def test_invalid_values(self, admin_client, workspace, project, states, data):
        response = _create(admin_client, workspace, project, **{"to_state_id": str(states["done"].id), **data})
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ProjectGitHubAutomation.objects.exists()

    def test_rules_of_another_project_are_not_reachable(self, admin_client, workspace, project, create_user):
        other = ProjectFactory(workspace=workspace, identifier="OT")
        ProjectMemberFactory(project=other, member=create_user, role=ADMIN)
        state = State.objects.create(name="Done", color="#000", group="completed", project=other)
        rule = ProjectGitHubAutomation.objects.create(project=other, trigger="pull_request_merged", to_state=state)
        response = admin_client.patch(
            _url(workspace.slug, project.id, f"{rule.id}/"), {"is_enabled": False}, format="json"
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert admin_client.delete(_url(workspace.slug, project.id, f"{rule.id}/")).status_code == 404


@pytest.mark.contract
@pytest.mark.django_db
class TestPermissions:
    @pytest.fixture
    def rule(self, project, states):
        return ProjectGitHubAutomation.objects.create(
            project=project, trigger="pull_request_merged", to_state=states["done"]
        )

    def _writes(self, client, workspace, project, rule, states):
        return [
            _create(client, workspace, project, trigger="pull_request_opened", to_state_id=str(states["progress"].id)),
            client.patch(_url(workspace.slug, project.id, f"{rule.id}/"), {"is_enabled": False}, format="json"),
            client.post(_url(workspace.slug, project.id, "reorder/"), {"ids": [str(rule.id)]}, format="json"),
            client.delete(_url(workspace.slug, project.id, f"{rule.id}/")),
        ]

    def test_member_reads_but_cannot_write(self, workspace, project, states, rule):
        client = _client_for(workspace, project, workspace_role=MEMBER, project_role=MEMBER)
        response = client.get(_url(workspace.slug, project.id))
        assert response.status_code == status.HTTP_200_OK
        assert [item["id"] for item in response.data["automations"]] == [str(rule.id)]
        for response in self._writes(client, workspace, project, rule, states):
            assert response.status_code == status.HTTP_403_FORBIDDEN
        rule.refresh_from_db()
        assert rule.is_enabled is True

    @pytest.mark.parametrize("project_role", [GUEST, None])
    def test_guests_and_non_members_get_403(self, workspace, project, states, rule, project_role):
        client = _client_for(workspace, project, workspace_role=MEMBER, project_role=project_role)
        assert client.get(_url(workspace.slug, project.id)).status_code == status.HTTP_403_FORBIDDEN
        for response in self._writes(client, workspace, project, rule, states):
            assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_project_admin_writes(self, workspace, project, states, rule):
        client = _client_for(workspace, project, workspace_role=MEMBER, project_role=ADMIN)
        statuses = [response.status_code for response in self._writes(client, workspace, project, rule, states)]
        assert statuses == [201, 200, 400, 204]  # reorder must list both rules

    def test_workspace_admin_in_the_project_writes(self, workspace, project, states, rule):
        client = _client_for(workspace, project, workspace_role=ADMIN, project_role=MEMBER)
        response = client.patch(_url(workspace.slug, project.id, f"{rule.id}/"), {"is_enabled": False}, format="json")
        assert response.status_code == status.HTTP_200_OK

    def test_workspace_admin_outside_the_project_gets_403(self, workspace, project, rule):
        client = _client_for(workspace, project, workspace_role=ADMIN)
        assert client.get(_url(workspace.slug, project.id)).status_code == status.HTTP_403_FORBIDDEN
