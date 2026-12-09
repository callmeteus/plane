# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub App helpers: the registration manifest, the manifest-code conversion,
the app JWT and installation access tokens.

The app is created from God Mode with GitHub's manifest flow
(https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest)
and its credentials live in the GITHUB_APP_* instance configuration keys. Its
OAuth client id/secret are written to GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET, so
"Log in with GitHub" uses the same app.
"""

# Python imports
import hashlib
import hmac
import os
import re
import time
from urllib.parse import quote

# Third party imports
import jwt
import requests

# Module imports
from plane.license.utils.instance_value import get_configuration_value

GITHUB_API_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"
REQUEST_TIMEOUT = 15

# GitHub limits app names to 34 characters
APP_NAME_MAX_LENGTH = 34
# Organization / user logins: alphanumerics and single hyphens, at most 39 characters
GITHUB_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

# Permissions and events the app asks for. Step 3 (installations + webhooks) relies on
# contents/pull_requests/metadata and the push/pull_request/create/delete events; the
# login relies on members (org restriction) and on the "Email addresses" account
# permission (GET /user/emails). GitHub rejects account (user) permissions in a manifest
# ("Default permission records resource is not included in the list"), so the admin turns
# Email addresses on in the app's settings after creating it (God Mode links there).
APP_PERMISSIONS = {
    "contents": "read",
    "pull_requests": "write",
    "metadata": "read",
    "members": "read",
}
APP_EVENTS = ["push", "pull_request", "create", "delete"]

# Instance configuration keys owned by the GitHub App
GITHUB_APP_KEYS = [
    "GITHUB_APP_ID",
    "GITHUB_APP_SLUG",
    "GITHUB_APP_HTML_URL",
    "GITHUB_APP_OWNER",
    "GITHUB_APP_OWNER_TYPE",
    "GITHUB_APP_CLIENT_ID",
    "GITHUB_APP_PRIVATE_KEY",
    "GITHUB_APP_WEBHOOK_SECRET",
]
# Keys whose values never leave the server (not even to instance admins)
GITHUB_APP_SECRET_KEYS = ["GITHUB_APP_PRIVATE_KEY", "GITHUB_APP_WEBHOOK_SECRET"]

# The app JWT may live at most 10 minutes; issue it 60s in the past for clock drift
JWT_BACKDATE_SECONDS = 60
JWT_LIFETIME_SECONDS = 9 * 60


class GitHubAppError(Exception):
    """A GitHub App call failed. The message never contains secrets."""


def _headers(token=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def is_valid_github_login(login):
    return bool(login) and bool(GITHUB_LOGIN_RE.match(login))


def default_app_name(web_url):
    """ "Plane <host>", cut to GitHub's 34 character limit."""
    host = re.sub(r"^https?://", "", web_url or "").split("/")[0]
    name = f"Plane {host}".strip() if host else "Plane"
    return name[:APP_NAME_MAX_LENGTH].strip()


def build_manifest(name, web_url, admin_url, public=False):
    """Manifest for the GitHub App registration form.

    ``web_url`` is the instance origin (where /auth/ and /api/ are served);
    ``admin_url`` is the God Mode page that finishes the flow.
    """
    web_url = web_url.rstrip("/")
    return {
        "name": name,
        "url": web_url,
        "hook_attributes": {"url": f"{web_url}/api/github/webhook/", "active": True},
        "redirect_url": admin_url,
        # GitHub matches the login redirect_uri exactly: register the app and space callbacks
        "callback_urls": [
            f"{web_url}/auth/github/callback/",
            f"{web_url}/auth/spaces/github/callback/",
        ],
        "setup_url": f"{web_url}/api/github/installations/callback/",
        "setup_on_update": True,
        "public": bool(public),
        "request_oauth_on_install": False,
        "default_permissions": dict(APP_PERMISSIONS),
        "default_events": list(APP_EVENTS),
    }


def manifest_form_url(state, organization=None):
    """Where the manifest form is POSTed on github.com."""
    if organization:
        return f"https://github.com/organizations/{quote(organization, safe='')}/settings/apps/new?state={state}"
    return f"https://github.com/settings/apps/new?state={state}"


def convert_manifest_code(code):
    """Exchange the temporary manifest code for the app's credentials.

    Returns GitHub's response (id, slug, html_url, owner, client_id, client_secret,
    webhook_secret, pem, ...). The code is valid for one hour and works once.
    """
    if not code or not re.match(r"^[A-Za-z0-9_-]+$", code):
        raise GitHubAppError("Invalid manifest code")
    try:
        response = requests.post(
            f"{GITHUB_API_URL}/app-manifests/{code}/conversions",
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        raise GitHubAppError("Could not reach GitHub")
    if response.status_code != 201:
        raise GitHubAppError(f"GitHub rejected the manifest code (HTTP {response.status_code})")
    try:
        data = response.json()
    except ValueError:
        raise GitHubAppError("Unexpected response from GitHub")
    required = ["id", "slug", "client_id", "client_secret", "pem"]
    if not isinstance(data, dict) or any(not data.get(key) for key in required):
        raise GitHubAppError("Unexpected response from GitHub")
    return data


def build_app_jwt(app_id, private_key, now=None):
    """JWT that authenticates as the app itself (RS256, iss = app id)."""
    if not app_id or not private_key:
        raise GitHubAppError("GitHub App is not configured")
    issued_at = int(now if now is not None else time.time())
    payload = {
        "iat": issued_at - JWT_BACKDATE_SECONDS,
        "exp": issued_at + JWT_LIFETIME_SECONDS,
        "iss": str(app_id),
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


def get_app_credentials():
    """(app_id, private_key) from the instance configuration."""
    app_id, private_key = get_configuration_value([
        {"key": "GITHUB_APP_ID", "default": os.environ.get("GITHUB_APP_ID", "")},
        {"key": "GITHUB_APP_PRIVATE_KEY", "default": os.environ.get("GITHUB_APP_PRIVATE_KEY", "")},
    ])
    return app_id, private_key


def get_installation_access_token(installation_id):
    """Installation access token (valid for one hour) for an installation of the app.

    Returns ``{"token": ..., "expires_at": ...}``.
    """
    if not str(installation_id).isdigit():
        raise GitHubAppError("Invalid installation id")
    app_id, private_key = get_app_credentials()
    app_jwt = build_app_jwt(app_id, private_key)
    try:
        response = requests.post(
            f"{GITHUB_API_URL}/app/installations/{installation_id}/access_tokens",
            headers=_headers(app_jwt),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        raise GitHubAppError("Could not reach GitHub")
    if response.status_code != 201:
        raise GitHubAppError(f"GitHub refused the installation token (HTTP {response.status_code})")
    data = response.json()
    if not data.get("token"):
        raise GitHubAppError("Unexpected response from GitHub")
    return {"token": data["token"], "expires_at": data.get("expires_at")}


def get_app_slug():
    (slug,) = get_configuration_value([
        {"key": "GITHUB_APP_SLUG", "default": os.environ.get("GITHUB_APP_SLUG", "")},
    ])
    return slug or ""


def is_app_configured():
    """Whether God Mode created the instance GitHub App (slug, id and private key are stored)."""
    app_id, private_key = get_app_credentials()
    return bool(get_app_slug() and app_id and private_key)


def get_webhook_secret():
    (secret,) = get_configuration_value([
        {"key": "GITHUB_APP_WEBHOOK_SECRET", "default": os.environ.get("GITHUB_APP_WEBHOOK_SECRET", "")},
    ])
    return secret or ""


def verify_webhook_signature(body, signature_header, secret):
    """Check GitHub's ``X-Hub-Signature-256`` (``sha256=<hex HMAC of the raw body>``) in constant time."""
    if not secret or not signature_header or not isinstance(body, (bytes, bytearray)):
        return False
    if not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), bytes(body), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature_header.encode())


def installation_url(app_slug, state):
    """Where a workspace admin installs the app; GitHub then redirects to the setup URL with ``state``."""
    return f"https://github.com/apps/{quote(app_slug, safe='')}/installations/new?state={quote(state, safe='')}"


def get_installation(installation_id):
    """``GET /app/installations/{id}`` as the app. Returns None when GitHub does not know the installation."""
    if not str(installation_id).isdigit():
        raise GitHubAppError("Invalid installation id")
    app_id, private_key = get_app_credentials()
    app_jwt = build_app_jwt(app_id, private_key)
    try:
        response = requests.get(
            f"{GITHUB_API_URL}/app/installations/{installation_id}",
            headers=_headers(app_jwt),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException:
        raise GitHubAppError("Could not reach GitHub")
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise GitHubAppError(f"GitHub refused the installation lookup (HTTP {response.status_code})")
    try:
        data = response.json()
    except ValueError:
        raise GitHubAppError("Unexpected response from GitHub")
    if not isinstance(data, dict) or not isinstance(data.get("account"), dict):
        raise GitHubAppError("Unexpected response from GitHub")
    return data


# GET /installation/repositories pages hold at most 100 repositories; stop after this many pages
REPOSITORIES_PAGE_SIZE = 100
REPOSITORIES_MAX_PAGES = 50


def list_installation_repositories(installation_id):
    """Every repository the installation can access (``GET /installation/repositories``, paginated)."""
    token = get_installation_access_token(installation_id)["token"]
    repositories = []
    for page in range(1, REPOSITORIES_MAX_PAGES + 1):
        try:
            response = requests.get(
                f"{GITHUB_API_URL}/installation/repositories",
                headers=_headers(token),
                params={"per_page": REPOSITORIES_PAGE_SIZE, "page": page},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException:
            raise GitHubAppError("Could not reach GitHub")
        if response.status_code != 200:
            raise GitHubAppError(f"GitHub refused the repository list (HTTP {response.status_code})")
        try:
            data = response.json()
        except ValueError:
            raise GitHubAppError("Unexpected response from GitHub")
        batch = data.get("repositories") if isinstance(data, dict) else None
        if not isinstance(batch, list):
            raise GitHubAppError("Unexpected response from GitHub")
        repositories.extend(repo for repo in batch if isinstance(repo, dict))
        total = data.get("total_count")
        if len(batch) < REPOSITORIES_PAGE_SIZE or (isinstance(total, int) and len(repositories) >= total):
            break
    return repositories
