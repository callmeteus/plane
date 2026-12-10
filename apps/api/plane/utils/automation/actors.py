# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who an automation acts as.

``run_as="automation"``: the workspace's "Automation" bot user (``is_bot=True``, ``bot_type="AUTOMATION"``),
created lazily. It is never added as a workspace or project member, so it does not show up in member pickers,
assignee lists or member counts, and bots can't sign in (``BOT_USER_LOGIN_FORBIDDEN``).

``run_as="owner"``: the rule's creator, as long as they can still edit work items in the item's project (active
project member with role Member or Admin; workspace rules also need an active Member/Admin workspace
membership). Otherwise the bot acts and the run says so.

The event actor (who caused the event: the user who changed the work item, or the Plane user signed in with the
GitHub account that authored a GitHub event) is separate: it is what the ``actor`` condition, ``{{actor.name}}``
and ``assign`` with ``include: ["actor"]`` use.
"""

# Python imports
import uuid
from urllib.parse import urlparse

# Django imports
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction

# Module imports
from plane.db.models import Account, AutomationRule, ProjectMember, User, WorkspaceMember
from plane.db.models.user import BotTypeEnum

BOT_DISPLAY_NAME = "Automation"
EDIT_ROLE = 15
OWNER_FALLBACK_NOTE = "The rule's owner can no longer edit work items in this project, so it ran as Automation."


def _bot_username(workspace_id):
    return f"automation_bot_{workspace_id}"


def get_or_create_bot_user(username, display_name, bot_type):
    """The bot user ``username``, created on first use. Bots are never workspace or project members (so they stay
    out of member pickers) and can't sign in."""
    bot = User.objects.filter(username=username).first()
    if bot is not None:
        return bot
    host = urlparse(settings.WEB_URL or "https://plane.so").hostname or "plane.so"
    try:
        with transaction.atomic():
            return User.objects.create(
                username=username,
                email=f"{username}@{host}",
                display_name=display_name,
                first_name=display_name,
                last_name="",
                is_bot=True,
                bot_type=bot_type,
                password=make_password(uuid.uuid4().hex),
                is_password_autoset=True,
            )
    except IntegrityError:
        return User.objects.get(username=username)


def get_automation_bot(workspace_id):
    return get_or_create_bot_user(_bot_username(workspace_id), BOT_DISPLAY_NAME, BotTypeEnum.AUTOMATION)


def can_edit_work_items(user, rule, project_id):
    if user is None or not user.is_active or user.is_bot:
        return False
    if not ProjectMember.objects.filter(
        project_id=project_id, member_id=user.id, is_active=True, role__gte=EDIT_ROLE
    ).exists():
        return False
    if rule.scope == AutomationRule.SCOPE_WORKSPACE:
        return WorkspaceMember.objects.filter(
            workspace_id=rule.workspace_id, member_id=user.id, is_active=True, role__gte=EDIT_ROLE
        ).exists()
    return True


def resolve_run_as(rule, project_id):
    """``(user, note)``: who makes the changes, and a note for the run when the owner could not be used."""
    if rule.run_as == AutomationRule.RUN_AS_OWNER:
        owner = rule.created_by
        if can_edit_work_items(owner, rule, project_id):
            return owner, None
        return get_automation_bot(rule.workspace_id), OWNER_FALLBACK_NOTE
    return get_automation_bot(rule.workspace_id), None


def github_author_user_id(link, project_id):
    """The Plane user signed in with the GitHub account that authored a development event, when they are an
    active member (Member/Admin) of the work item's project; else None."""
    value = (link.metadata or {}).get("author_id")
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if not isinstance(value, int):
        return None
    user_ids = list(
        Account.objects.filter(provider="github", provider_account_id=str(value)).values_list("user_id", flat=True)
    )
    if not user_ids:
        return None
    member = (
        ProjectMember.objects.filter(
            project_id=project_id,
            member_id__in=user_ids,
            is_active=True,
            role__gte=EDIT_ROLE,
            member__is_active=True,
        )
        .values_list("member_id", flat=True)
        .first()
    )
    return str(member) if member else None
