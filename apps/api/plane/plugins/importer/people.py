# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plane users and memberships for the people of an import (the project link option ``create_members``).

For each person an importer lists in :attr:`ExternalItem.people` (assignee, reporter, comment authors):

- skipped: bots / apps (``is_bot``), people inactive in the source, hidden or invalid emails and no-reply addresses;
- no Plane user with that email → one is created like an invited user signing up (random password with
  ``is_password_autoset``, so they sign in with a magic code or OAuth; email not marked verified), with the source's
  name and avatar URL;
- an existing user that is deactivated or a bot is left alone;
- no workspace membership → a Member (15) membership; an existing one is never changed (no role change, and a
  membership an admin deactivated is not reactivated);
- no project membership → Member of the linked project (Guest when the person is a workspace Guest); an existing one
  is never changed. Team access (``plane.utils.team_access``) is then synced for the new project members.

Security: the emails come from the source configured by a workspace admin (the workspace settings of the plugin are
admin-only), and the link option can only be turned on by a workspace admin (``ProjectPluginLinkEndpoint``). Adding a
person here is what a workspace admin can do with an invitation; nobody gets a role above Member.
"""

# Python imports
import logging
import re
import uuid
from dataclasses import dataclass, field

# Django imports
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

# Module imports
from plane.db.models import Profile, ProjectMember, User, WorkspaceMember

logger = logging.getLogger("plane.worker")

MEMBER_ROLE = 15
GUEST_ROLE = 5
MAX_PEOPLE_PER_CALL = 500
NAME_MAX_LENGTH = 255
NOREPLY_DOMAINS = ("noreply.github.com", "connect.atlassian.com")
NOREPLY_LOCAL_RE = re.compile(r"(^|[._+-])(no-?reply|do-?not-?reply|mailer-daemon)($|[._+-])", re.IGNORECASE)


def usable_email(email):
    """The lowercase email, or "" when it is missing, invalid or a no-reply / app address."""
    value = str(email or "").strip().lower()
    if not value or len(value) > 254:
        return ""
    try:
        validate_email(value)
    except ValidationError:
        return ""
    local, _, domain = value.rpartition("@")
    if any(domain == d or domain.endswith(f".{d}") for d in NOREPLY_DOMAINS):
        return ""
    if NOREPLY_LOCAL_RE.search(local):
        return ""
    return value


def _names(display_name):
    parts = str(display_name or "").strip().split()
    if not parts:
        return "", ""
    return parts[0][:NAME_MAX_LENGTH], " ".join(parts[1:])[:NAME_MAX_LENGTH]


@dataclass
class MembersResult:
    users_created: list = field(default_factory=list)
    workspace_members_added: list = field(default_factory=list)
    project_members_added: list = field(default_factory=list)
    # emails left out because an admin deactivated the user or their membership
    left_out: list = field(default_factory=list)


def _create_user(email, person):
    first_name, last_name = _names(getattr(person, "name", ""))
    avatar = str(getattr(person, "avatar_url", "") or "").strip()
    user = User(
        email=email,
        username=uuid.uuid4().hex,
        first_name=first_name,
        last_name=last_name,
        display_name=(str(getattr(person, "name", "") or "").strip() or User.get_display_name(email))[:255],
        avatar=avatar if avatar.startswith("https://") and len(avatar) <= 2000 else "",
        is_password_autoset=True,
    )
    user.set_password(uuid.uuid4().hex)
    try:
        with transaction.atomic():
            user.save()
            Profile.objects.create(user=user)
    except IntegrityError:
        # created meanwhile (e.g. the person signed up)
        existing = User.objects.filter(email=email).first()
        if existing is None:
            raise
        return existing, False
    return user, True


def ensure_members(workspace, project, people, actor_id=None):
    """Users and memberships for ``people`` (see the module docstring). Returns a :class:`MembersResult`."""
    from plane.utils.team_access import sync_team_project_access

    result = MembersResult()
    wanted = {}
    for person in people or []:
        if getattr(person, "is_bot", False) or getattr(person, "is_active", True) is False:
            continue
        email = usable_email(getattr(person, "email", ""))
        if email and email not in wanted:
            wanted[email] = person
        if len(wanted) >= MAX_PEOPLE_PER_CALL:
            break
    if not wanted:
        return result

    users = {u.email.lower(): u for u in User.objects.filter(email__in=list(wanted))}
    workspace_roles = {
        m.member_id: m for m in WorkspaceMember.objects.filter(workspace=workspace, member__email__in=list(wanted))
    }
    project_members = {
        m.member_id: m for m in ProjectMember.objects.filter(project=project, member__email__in=list(wanted))
    }
    new_project_members = []
    for email, person in wanted.items():
        user = users.get(email)
        if user is None:
            user, created = _create_user(email, person)
            if created:
                result.users_created.append(email)
        if user.is_bot or not user.is_active:
            result.left_out.append(email)
            continue

        membership = workspace_roles.get(user.id)
        if membership is None:
            try:
                with transaction.atomic():
                    membership = WorkspaceMember(workspace=workspace, member=user, role=MEMBER_ROLE)
                    membership.save(created_by_id=actor_id)
                result.workspace_members_added.append(email)
            except IntegrityError:
                membership = WorkspaceMember.objects.filter(workspace=workspace, member=user).first()
                if membership is None:
                    raise
        if not membership.is_active:
            result.left_out.append(email)
            continue

        project_member = project_members.get(user.id)
        if project_member is None:
            try:
                with transaction.atomic():
                    project_member = ProjectMember(
                        project=project,
                        workspace=workspace,
                        member=user,
                        role=MEMBER_ROLE if membership.role >= MEMBER_ROLE else GUEST_ROLE,
                    )
                    project_member.save(created_by_id=actor_id)
                result.project_members_added.append(email)
                new_project_members.append(user.id)
            except IntegrityError:
                logger.info("Project member %s already exists", email)
        elif not project_member.is_active:
            result.left_out.append(email)

    if new_project_members:
        sync_team_project_access(workspace.id, project_ids=[project.id], user_ids=new_project_members)
    if result.workspace_members_added:
        slug = workspace.slug
        transaction.on_commit(lambda: _invalidate_members_cache(slug))
    return result


def _invalidate_members_cache(slug):
    from plane.utils.cache import invalidate_cache_directly

    try:
        invalidate_cache_directly(path=f"/api/workspaces/{slug}/members/", user=False, multiple=True)
    except Exception:  # noqa: BLE001 - the cache is best effort
        logger.warning("Could not invalidate the members cache of %s", slug)
