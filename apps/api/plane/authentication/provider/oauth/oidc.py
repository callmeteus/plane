# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import logging
import os
from datetime import datetime, timedelta
from urllib.parse import urlencode, urlparse
import pytz
import requests

# Module imports
from plane.authentication.adapter.oauth import OauthAdapter
from plane.license.utils.instance_value import get_configuration_value
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.utils.exception_logger import log_exception
from plane.utils.identity_groups import parse_groups_claim, sync_identity_group_memberships

DISCOVERY_PATH = "/.well-known/openid-configuration"
DISCOVERY_TIMEOUT_SECONDS = 10
GROUPS_SCOPE = "groups"

logger = logging.getLogger("plane.authentication")


def _is_http_url(value):
    parsed = urlparse(value or "")
    return parsed.scheme in ("https", "http") and bool(parsed.netloc)


class OIDCOAuthProvider(OauthAdapter):
    """Generic OpenID Connect provider (Authentik, Keycloak, Okta...).

    The endpoints come from the issuer's discovery document, so the admin only
    configures the issuer URL, the client id and the client secret.
    """

    provider = "oidc"
    scope = "openid email profile"

    def __init__(self, request, code=None, state=None, callback=None):
        (OIDC_ISSUER_URL, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET, OIDC_GROUPS_CLAIM) = get_configuration_value(
            [
                {
                    "key": "OIDC_ISSUER_URL",
                    "default": os.environ.get("OIDC_ISSUER_URL"),
                },
                {
                    "key": "OIDC_CLIENT_ID",
                    "default": os.environ.get("OIDC_CLIENT_ID"),
                },
                {
                    "key": "OIDC_CLIENT_SECRET",
                    "default": os.environ.get("OIDC_CLIENT_SECRET"),
                },
                {
                    "key": "OIDC_GROUPS_CLAIM",
                    "default": os.environ.get("OIDC_GROUPS_CLAIM", "groups"),
                },
            ]
        )

        if not (OIDC_ISSUER_URL and OIDC_CLIENT_ID and OIDC_CLIENT_SECRET) or not _is_http_url(OIDC_ISSUER_URL):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"],
                error_message="OIDC_NOT_CONFIGURED",
            )

        # The claim with the user's groups; empty turns the workspace group sync off.
        self.groups_claim = (OIDC_GROUPS_CLAIM or "").strip()
        # None until the provider's user info is read: the sync only runs once the claim was read.
        self.groups = None
        if self.groups_claim:
            self.scope = f"{self.scope} {GROUPS_SCOPE}"

        discovery = self.__discover(OIDC_ISSUER_URL)
        self.token_url = discovery["token_endpoint"]
        self.userinfo_url = discovery["userinfo_endpoint"]

        client_id = OIDC_CLIENT_ID
        client_secret = OIDC_CLIENT_SECRET

        redirect_uri = f"{'https' if request.is_secure() else 'http'}://{request.get_host()}/auth/oidc/callback/"
        url_params = {
            "client_id": client_id,
            "scope": self.scope,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
        auth_url = f"{discovery['authorization_endpoint']}?{urlencode(url_params)}"

        super().__init__(
            request,
            self.provider,
            client_id,
            self.scope,
            redirect_uri,
            auth_url,
            self.token_url,
            self.userinfo_url,
            client_secret,
            code,
            callback=callback,
        )

    def __discover(self, issuer_url):
        """Read the endpoints from <issuer>/.well-known/openid-configuration."""
        issuer = issuer_url.rstrip("/")
        try:
            response = requests.get(f"{issuer}{DISCOVERY_PATH}", timeout=DISCOVERY_TIMEOUT_SECONDS)
            response.raise_for_status()
            document = response.json()
        except (requests.RequestException, ValueError):
            # Discovery runs before the adapter sets self.logger
            logger.warning("Error reading the OIDC discovery document")
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_OAUTH_PROVIDER_ERROR"],
                error_message="OIDC_OAUTH_PROVIDER_ERROR",
            )

        endpoints = ("authorization_endpoint", "token_endpoint", "userinfo_endpoint")
        # The document must describe the configured issuer (OpenID Connect Discovery 1.0, section 4.3),
        # and every endpoint must be an absolute http(s) URL.
        if (
            not isinstance(document, dict)
            or str(document.get("issuer", "")).rstrip("/") != issuer
            or not all(_is_http_url(document.get(key)) for key in endpoints)
        ):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"],
                error_message="OIDC_NOT_CONFIGURED",
            )
        return document

    def allows_signup_without_invite(self):
        # Who may sign in is decided by the identity provider (groups, policies),
        # so the admin can let it create Plane accounts while public sign-up stays off.
        (OIDC_ALLOW_SIGNUP,) = get_configuration_value(
            [
                {
                    "key": "OIDC_ALLOW_SIGNUP",
                    "default": os.environ.get("OIDC_ALLOW_SIGNUP", "1"),
                },
            ]
        )
        return OIDC_ALLOW_SIGNUP == "1"

    def set_token_data(self):
        data = {
            "code": self.code,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": self.redirect_uri,
            "grant_type": "authorization_code",
        }
        headers = {"Accept": "application/json"}
        token_response = self.get_user_token(data=data, headers=headers)
        super().set_token_data(
            {
                "access_token": token_response.get("access_token"),
                "refresh_token": token_response.get("refresh_token", None),
                "access_token_expired_at": (
                    datetime.now(tz=pytz.utc) + timedelta(seconds=token_response.get("expires_in"))
                    if token_response.get("expires_in")
                    else None
                ),
                "refresh_token_expired_at": None,
                "id_token": token_response.get("id_token", ""),
            }
        )

    def set_user_data(self):
        user_info_response = self.get_user_response()

        email = user_info_response.get("email")
        email_verified = user_info_response.get("email_verified")
        # Only trust an address the provider says it verified. Otherwise anybody who
        # can set their own email on the provider could take over an existing Plane
        # account with that address (same reasoning as GHSA-7j95-vh8g-f365 for Gitea).
        if not email or email_verified not in (True, "true", "True"):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"],
                error_message="OAUTH_PROVIDER_UNVERIFIED_EMAIL",
            )

        subject = user_info_response.get("sub")
        if not subject:
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_OAUTH_PROVIDER_ERROR"],
                error_message="OIDC_OAUTH_PROVIDER_ERROR",
            )

        if self.groups_claim:
            self.groups = parse_groups_claim(user_info_response.get(self.groups_claim))
            if self.groups is None:
                logger.warning(
                    "The OIDC user info has no list in the %s claim: workspace groups not synced", self.groups_claim
                )

        first_name = user_info_response.get("given_name") or user_info_response.get("name")
        last_name = user_info_response.get("family_name") or ""
        if not first_name:
            first_name = user_info_response.get("preferred_username") or ""

        super().set_user_data(
            {
                "email": email,
                "user": {
                    "provider_id": str(subject),
                    "email": email,
                    "avatar": user_info_response.get("picture"),
                    "first_name": first_name,
                    "last_name": last_name,
                    "is_password_autoset": True,
                },
            }
        )

    def authenticate(self):
        user = super().authenticate()
        self.sync_workspace_groups(user)
        return user

    def sync_workspace_groups(self, user):
        """Join/leave the workspaces linked to the user's groups. A failure here never fails the sign in."""
        if not self.groups_claim or self.groups is None:
            return
        try:
            sync_identity_group_memberships(user, self.groups)
        except Exception as e:
            log_exception(e)
