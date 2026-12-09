# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub App installation of a workspace, its setup callback and the webhook receiver.

Flow: a workspace admin asks for the connect URL (signed ``state`` with the workspace and the user),
installs the instance GitHub App on GitHub, and GitHub redirects the browser to the setup callback.
The callback only links an installation it can verify (see ``GitHubInstallationCallbackEndpoint``).
An installation made straight from GitHub (no ``state``, e.g. the "Install" button GitHub shows right
after the app is created from God Mode) is verified the same way and handed, in a signed token, to a
web page where the user picks which of their workspaces gets it (``GitHubPendingInstallationEndpoint``).
GitHub then sends webhooks for that installation to ``/api/github/webhook/``; they are verified with
the app's webhook secret, deduplicated and processed in Celery (``plane.utils.github_development``).
"""

# Python imports
import json
import logging
from datetime import timedelta
from urllib.parse import urlencode

# Django imports
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.http import HttpResponseRedirect
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.authentication.session import BaseSessionAuthentication
from plane.bgtasks.github_webhook_task import process_github_webhook
from plane.db.models import Workspace, WorkspaceGitHubInstallation, WorkspaceMember
from plane.utils.github_app import (
    GitHubAppError,
    get_app_slug,
    get_installation,
    get_webhook_secret,
    installation_url,
    is_app_configured,
    verify_webhook_signature,
)
from plane.utils.github_development import (
    EVENT_HANDLERS,
    InstallationLinkError,
    link_installation,
    linked_installation,
    parse_github_datetime,
    sync_installation,
)
from plane.utils.host import base_host

from ..base import BaseAPIView

logger = logging.getLogger("plane.api")

INSTALL_STATE_SALT = "plane.github.workspace-installation"
INSTALL_STATE_MAX_AGE = 30 * 60
# A fresh installation (setup_action=install) must have been created this recently on GitHub
INSTALL_MAX_AGE = timedelta(minutes=15)
# Token carrying an installation made without ``state`` to the workspace picker, bound to the user
PENDING_INSTALL_SALT = "plane.github.pending-installation"
PENDING_INSTALL_MAX_AGE = 15 * 60
# Web page where the user picks the workspace of such an installation (and sees callback errors that
# have no workspace to go back to)
INSTALL_PAGE_PATH = "/installations/github"
DELIVERY_CACHE_PREFIX = "github_webhook_delivery"
DELIVERY_CACHE_TTL = 24 * 60 * 60


def serialize_installation(installation):
    return {
        "id": str(installation.id),
        "installation_id": installation.installation_id,
        "account_login": installation.account_login,
        "account_type": installation.account_type,
        "account_avatar_url": installation.account_avatar_url,
        "repository_selection": installation.repository_selection,
        "suspended_at": installation.suspended_at,
        "manage_url": installation.manage_url,
        "created_at": installation.created_at,
        "repositories": [
            {
                "id": str(repository.id),
                "repository_id": repository.repository_id,
                "full_name": repository.full_name,
                "html_url": repository.html_url,
                "private": repository.private,
            }
            for repository in installation.repositories.all().order_by("full_name")
        ],
    }


def _is_workspace_admin(user, workspace_id):
    return WorkspaceMember.objects.filter(
        workspace_id=workspace_id, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _is_fresh_installation(data, max_age=INSTALL_MAX_AGE):
    created_at = parse_github_datetime(data.get("created_at"))
    return created_at is not None and timezone.now() - created_at <= max_age


def _account_summary(data):
    account = data.get("account") if isinstance(data.get("account"), dict) else {}
    return {
        "login": account.get("login") if isinstance(account.get("login"), str) else "",
        "type": account.get("type") if isinstance(account.get("type"), str) else "",
        "avatar_url": account.get("avatar_url") if isinstance(account.get("avatar_url"), str) else "",
    }


def _load_pending_installation(raw, user):
    """``(payload, None)`` for a valid picker token of ``user``, else ``(None, error code)``."""
    if not isinstance(raw, str) or not raw:
        return None, "invalid_token"
    try:
        payload = signing.loads(raw, salt=PENDING_INSTALL_SALT, max_age=PENDING_INSTALL_MAX_AGE)
    except signing.SignatureExpired:
        return None, "expired_token"
    except signing.BadSignature:
        return None, "invalid_token"
    if not isinstance(payload, dict) or str(payload.get("u")) != str(user.id):
        return None, "invalid_token"
    installation_id = payload.get("i")
    if isinstance(installation_id, bool) or not isinstance(installation_id, int):
        return None, "invalid_token"
    return payload, None


class WorkspaceGitHubConnectEndpoint(BaseAPIView):
    """``GET``: the GitHub URL where a workspace admin installs the app (with a signed ``state``)."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        if not is_app_configured():
            return Response(
                {"error": "The GitHub App is not configured on this instance"}, status=status.HTTP_400_BAD_REQUEST
            )
        workspace = Workspace.objects.get(slug=slug)
        state = signing.dumps({"w": str(workspace.id), "u": str(request.user.id)}, salt=INSTALL_STATE_SALT)
        return Response({"url": installation_url(get_app_slug(), state)}, status=status.HTTP_200_OK)


class WorkspaceGitHubInstallationEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        installation = WorkspaceGitHubInstallation.objects.filter(workspace__slug=slug).order_by("-created_at").first()
        return Response(
            {
                "is_app_configured": is_app_configured(),
                "installation": serialize_installation(installation) if installation else None,
            },
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug):
        # Unlinks only: the app stays installed on GitHub and the work items keep their development links
        for installation in WorkspaceGitHubInstallation.objects.filter(workspace__slug=slug):
            installation.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkspaceGitHubInstallationSyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        installation = WorkspaceGitHubInstallation.objects.filter(workspace__slug=slug).order_by("-created_at").first()
        if installation is None:
            return Response({"error": "GitHub is not connected"}, status=status.HTTP_404_NOT_FOUND)
        try:
            sync_installation(installation)
        except GitHubAppError as error:
            logger.warning("GitHub installation sync failed: %s", error)
            return Response({"error": "Could not sync with GitHub"}, status=status.HTTP_502_BAD_GATEWAY)
        installation.refresh_from_db()
        return Response(serialize_installation(installation), status=status.HTTP_200_OK)


class GitHubInstallationCallbackEndpoint(BaseAPIView):
    """Setup URL of the GitHub App: GitHub redirects the browser here after an install or an update.

    Nothing in the query string is trusted as is:

    - ``state`` must be signed by us (salted, at most 30 minutes old) and name the signed-in user, who
      must still be an admin of the workspace in it;
    - the installation is read from GitHub with the app JWT;
    - an installation linked to another workspace is never moved;
    - ``setup_action=install`` only links an installation GitHub created in the last 15 minutes (or one
      already linked to this workspace), so an old installation id can't be claimed;
    - ``setup_action=update`` only refreshes an installation already linked to the workspace. GitHub sends
      updates made from its settings pages without our ``state``: then the installation's own workspace
      is used, and the user must be an admin of it.
    - ``setup_action=install`` without ``state`` (installed straight from GitHub) never links anything by
      itself: once the installation is verified as above, the signed-in user gets a signed, short-lived
      token bound to them and picks one of the workspaces they admin on the web page. Signed-out users
      sign in first and come back here.
    """

    authentication_classes = [BaseSessionAuthentication]
    permission_classes = [AllowAny]

    def _redirect(self, request, workspace_slug=None, error=None):
        base = base_host(request=request, is_app=True).rstrip("/")
        if not workspace_slug:
            query = urlencode({"github_error": error or "invalid_request"})
            return HttpResponseRedirect(f"{base}{INSTALL_PAGE_PATH}?{query}")
        query = urlencode({"github_error": error}) if error else urlencode({"github": "connected"})
        return HttpResponseRedirect(f"{base}/{workspace_slug}/settings/github?{query}")

    def get(self, request):
        installation_id = request.GET.get("installation_id", "")
        setup_action = request.GET.get("setup_action", "")
        raw_state = request.GET.get("state", "")

        if raw_state:
            try:
                state = signing.loads(raw_state, salt=INSTALL_STATE_SALT, max_age=INSTALL_STATE_MAX_AGE)
            except signing.SignatureExpired:
                return self._redirect(request, error="expired_state")
            except signing.BadSignature:
                return self._redirect(request, error="invalid_state")
            workspace = Workspace.objects.filter(id=state.get("w") if isinstance(state, dict) else None).first()
            if workspace is None:
                return self._redirect(request, error="invalid_state")
            if not request.user.is_authenticated or str(request.user.id) != str(state.get("u")):
                return self._redirect(request, workspace.slug, "wrong_user")
        elif setup_action == "install" and installation_id.isdigit():
            if not request.user.is_authenticated:
                # sign in first: the page sends the browser back here with the same installation id
                base = base_host(request=request, is_app=True).rstrip("/")
                next_path = f"{INSTALL_PAGE_PATH}?{urlencode({'installation_id': installation_id})}"
                return HttpResponseRedirect(f"{base}/?{urlencode({'next_path': next_path})}")
            linked = (
                WorkspaceGitHubInstallation.objects.filter(installation_id=int(installation_id))
                .select_related("workspace")
                .first()
            )
            if linked is None:
                return self._pick_workspace(request, int(installation_id))
            # already linked (e.g. the callback opened twice): refreshed below like an update, by its admins only
            if not _is_workspace_admin(request.user, linked.workspace_id):
                return self._redirect(request, error="installation_linked_elsewhere")
            workspace = linked.workspace
        elif setup_action == "update" and installation_id.isdigit() and request.user.is_authenticated:
            linked = (
                WorkspaceGitHubInstallation.objects.filter(installation_id=int(installation_id))
                .select_related("workspace")
                .first()
            )
            if linked is None:
                return self._redirect(request, error="installation_not_linked")
            workspace = linked.workspace
        elif setup_action == "request":
            return self._redirect(request, error="install_requested")
        else:
            return self._redirect(request, error="invalid_state")

        if not _is_workspace_admin(request.user, workspace.id):
            return self._redirect(request, workspace.slug, "not_admin")
        if setup_action == "request":
            # an organization member asked an owner to install the app; nothing to link yet
            return self._redirect(request, workspace.slug, "install_requested")
        if setup_action not in ("install", "update") or not installation_id.isdigit():
            return self._redirect(request, workspace.slug, "invalid_request")
        installation_id = int(installation_id)

        existing = WorkspaceGitHubInstallation.objects.filter(installation_id=installation_id).first()
        if existing is not None and existing.workspace_id != workspace.id:
            return self._redirect(request, workspace.slug, "installation_linked_elsewhere")
        if setup_action == "update" and existing is None:
            return self._redirect(request, workspace.slug, "installation_not_linked")

        try:
            data = get_installation(installation_id)
        except GitHubAppError as error:
            logger.warning("GitHub installation lookup failed: %s", error)
            return self._redirect(request, workspace.slug, "github_unreachable")
        if data is None or data.get("id") != installation_id:
            return self._redirect(request, workspace.slug, "installation_not_found")

        if setup_action == "install" and existing is None and not _is_fresh_installation(data):
            return self._redirect(request, workspace.slug, "installation_too_old")

        try:
            installation = link_installation(workspace, data, user=request.user)
        except InstallationLinkError:
            return self._redirect(request, workspace.slug, "installation_linked_elsewhere")
        try:
            sync_installation(installation)
        except GitHubAppError as error:
            # linked; the repository list can be synced again from the settings page
            logger.warning("GitHub repository sync failed: %s", error)
            return self._redirect(request, workspace.slug, "sync_failed")
        return self._redirect(request, workspace.slug)

    def _pick_workspace(self, request, installation_id):
        """Verify an installation made without ``state`` and send the user to the workspace picker."""
        try:
            data = get_installation(installation_id)
        except GitHubAppError as error:
            logger.warning("GitHub installation lookup failed: %s", error)
            return self._redirect(request, error="github_unreachable")
        if data is None or data.get("id") != installation_id:
            return self._redirect(request, error="installation_not_found")
        if not _is_fresh_installation(data):
            return self._redirect(request, error="installation_too_old")
        token = signing.dumps(
            {"i": installation_id, "u": str(request.user.id), "a": _account_summary(data)}, salt=PENDING_INSTALL_SALT
        )
        base = base_host(request=request, is_app=True).rstrip("/")
        return HttpResponseRedirect(f"{base}{INSTALL_PAGE_PATH}?{urlencode({'token': token})}")


class GitHubPendingInstallationEndpoint(BaseAPIView):
    """An installation made straight from GitHub, waiting for the user to pick its workspace.

    ``GET ?token=``: the GitHub account and the workspaces the user admins. ``POST {token, workspace_slug}``:
    links the installation to that workspace (the user must admin it) and syncs its repositories. The token
    comes from the setup callback; the installation is read from GitHub again before linking, and one linked
    to another workspace is never moved.
    """

    def get(self, request):
        pending, error = _load_pending_installation(request.GET.get("token"), request.user)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        if WorkspaceGitHubInstallation.objects.filter(installation_id=pending["i"]).exists():
            return Response({"error": "installation_linked_elsewhere"}, status=status.HTTP_409_CONFLICT)
        workspaces = Workspace.objects.filter(
            workspace_member__member=request.user,
            workspace_member__role=ROLE.ADMIN.value,
            workspace_member__is_active=True,
        ).order_by("name")
        account = pending.get("a") if isinstance(pending.get("a"), dict) else {}
        return Response(
            {
                "account_login": account.get("login", ""),
                "account_type": account.get("type", ""),
                "account_avatar_url": account.get("avatar_url", ""),
                "workspaces": [
                    {
                        "id": str(workspace.id),
                        "slug": workspace.slug,
                        "name": workspace.name,
                        "logo_url": workspace.logo_url,
                    }
                    for workspace in workspaces
                ],
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        pending, error = _load_pending_installation(request.data.get("token"), request.user)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)
        installation_id = pending["i"]
        slug = request.data.get("workspace_slug")
        workspace = Workspace.objects.filter(slug=slug).first() if isinstance(slug, str) and slug else None
        if workspace is None or not _is_workspace_admin(request.user, workspace.id):
            return Response({"error": "not_admin"}, status=status.HTTP_403_FORBIDDEN)

        existing = WorkspaceGitHubInstallation.objects.filter(installation_id=installation_id).first()
        if existing is not None and existing.workspace_id != workspace.id:
            return Response({"error": "installation_linked_elsewhere"}, status=status.HTTP_409_CONFLICT)

        try:
            data = get_installation(installation_id)
        except GitHubAppError as error:
            logger.warning("GitHub installation lookup failed: %s", error)
            return Response({"error": "github_unreachable"}, status=status.HTTP_502_BAD_GATEWAY)
        if data is None or data.get("id") != installation_id:
            return Response({"error": "installation_not_found"}, status=status.HTTP_400_BAD_REQUEST)
        # the callback only signs fresh installations; the token's own lifetime is the extra time allowed here
        max_age = INSTALL_MAX_AGE + timedelta(seconds=PENDING_INSTALL_MAX_AGE)
        if existing is None and not _is_fresh_installation(data, max_age):
            return Response({"error": "installation_too_old"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            installation = link_installation(workspace, data, user=request.user)
        except InstallationLinkError:
            return Response({"error": "installation_linked_elsewhere"}, status=status.HTTP_409_CONFLICT)
        try:
            sync_installation(installation)
        except GitHubAppError as error:
            # linked; the repository list can be synced again from the settings page
            logger.warning("GitHub repository sync failed: %s", error)
            return Response({"workspace_slug": workspace.slug, "sync_failed": True}, status=status.HTTP_200_OK)
        return Response({"workspace_slug": workspace.slug, "sync_failed": False}, status=status.HTTP_200_OK)


class GitHubWebhookEndpoint(BaseAPIView):
    """Receives the GitHub App webhooks. Verified with ``X-Hub-Signature-256``, answered with 202 at once."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def post(self, request):
        try:
            body = request.body
        except RequestDataTooBig:
            return Response({"error": "Payload too large"}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

        secret = get_webhook_secret()
        if not secret or not verify_webhook_signature(body, request.headers.get("X-Hub-Signature-256", ""), secret):
            return Response({"error": "Invalid signature"}, status=status.HTTP_401_UNAUTHORIZED)

        event = request.headers.get("X-GitHub-Event", "")
        delivery_id = request.headers.get("X-GitHub-Delivery", "")
        if event == "ping":
            return Response({"status": "pong"}, status=status.HTTP_200_OK)

        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return Response({"error": "Invalid payload"}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(payload, dict):
            return Response({"error": "Invalid payload"}, status=status.HTTP_400_BAD_REQUEST)

        if delivery_id:
            if not cache.add(f"{DELIVERY_CACHE_PREFIX}:{delivery_id[:100]}", 1, DELIVERY_CACHE_TTL):
                return Response({"status": "duplicate"}, status=status.HTTP_202_ACCEPTED)

        if event not in EVENT_HANDLERS:
            return Response({"status": "ignored"}, status=status.HTTP_202_ACCEPTED)
        # Installations nobody linked to a workspace (e.g. a public app installed by a stranger) are ignored
        if linked_installation(payload) is None:
            return Response({"status": "ignored"}, status=status.HTTP_202_ACCEPTED)

        process_github_webhook.delay(event, payload, delivery_id)
        return Response({"status": "queued"}, status=status.HTTP_202_ACCEPTED)
