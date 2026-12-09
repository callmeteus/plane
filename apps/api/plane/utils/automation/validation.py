# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Validate and normalize a rule's trigger, conditions and actions against the registry.

Every function returns a normalized copy (unknown keys dropped, defaults filled in, ids as strings) or raises
``rest_framework.serializers.ValidationError``. Ids are checked against the rule's scope: a project rule may
only reference that project's states / labels / cycles / modules; a workspace rule may reference those of the
projects it applies to (``project_ids``, or every project of the workspace). Users must be active workspace
members.
"""

# Python imports
import logging
import re
import uuid
from datetime import date
from urllib.parse import urlparse

# Django imports
from django.conf import settings

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import Cycle, Label, Module, Project, State, WorkspaceMember
from plane.utils.automation import registry as R
from plane.utils.ip_address import validate_url

logger = logging.getLogger(__name__)

REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
BRANCH_RE = re.compile(r"^[^\s~^:?*\[\\]{1,255}$")


def _error(path, message):
    return serializers.ValidationError({path: [message]})


class Scope:
    """What ids a rule may reference: the project of a project rule, or the projects a workspace rule applies to."""

    def __init__(self, workspace, project=None, project_ids=None):
        self.workspace = workspace
        self.project = project
        if project is not None:
            self.project_ids = [str(project.id)]
        elif project_ids:
            self.project_ids = [str(pid) for pid in project_ids]
        else:
            self.project_ids = None  # every project of the workspace

    def _projects_filter(self):
        if self.project_ids is None:
            return {"workspace_id": self.workspace.id}
        return {"workspace_id": self.workspace.id, "project_id__in": self.project_ids}

    def existing(self, kind, ids):
        """The subset of ``ids`` (strings) that exist in this scope for the value kind."""
        if not ids:
            return set()
        if kind == R.KIND_STATES:
            queryset = State.objects.filter(**self._projects_filter())
        elif kind == R.KIND_LABELS:
            queryset = Label.objects.filter(**self._projects_filter())
        elif kind == R.KIND_CYCLES:
            queryset = Cycle.objects.filter(**self._projects_filter())
        elif kind == R.KIND_MODULES:
            queryset = Module.objects.filter(**self._projects_filter())
        elif kind == R.KIND_USERS:
            return {
                str(member_id)
                for member_id in WorkspaceMember.objects.filter(
                    workspace_id=self.workspace.id, is_active=True, member_id__in=ids, member__is_bot=False
                ).values_list("member_id", flat=True)
            }
        elif kind == R.KIND_PROJECTS:
            queryset = Project.objects.filter(workspace_id=self.workspace.id, archived_at__isnull=True)
        else:  # pragma: no cover - programming error
            raise ValueError(kind)
        return {str(pk) for pk in queryset.filter(pk__in=ids).values_list("pk", flat=True)}


def _uuid_list(value, path, max_items=R.MAX_IDS):
    if value is None:
        return []
    if not isinstance(value, list):
        raise _error(path, "Must be a list.")
    if len(value) > max_items:
        raise _error(path, f"At most {max_items} items.")
    result = []
    for item in value:
        try:
            normalized = str(uuid.UUID(str(item)))
        except (ValueError, TypeError, AttributeError):
            raise _error(path, "Invalid id.")
        if normalized not in result:
            result.append(normalized)
    return result


def _ids(scope, kind, value, path, required=False):
    ids = _uuid_list(value, path)
    if required and not ids:
        raise _error(path, "At least one value is required.")
    missing = set(ids) - scope.existing(kind, ids)
    if missing:
        raise _error(path, f"Unknown or out-of-scope {kind}.")
    return ids


def _one_id(scope, kind, value, path):
    if value in (None, ""):
        return None
    return _ids(scope, kind, [value], path)[0]


def _choices(value, options, path, required=False):
    if value is None:
        value = []
    if not isinstance(value, list):
        raise _error(path, "Must be a list.")
    result = []
    for item in value:
        if item not in options:
            raise _error(path, f"Invalid value {item!r}.")
        if item not in result:
            result.append(item)
    if required and not result:
        raise _error(path, "At least one value is required.")
    return result


def _choice(value, options, path, required=True, default=None):
    if value in (None, ""):
        if required and default is None:
            raise _error(path, "This field is required.")
        return default
    if value not in options:
        raise _error(path, f"Invalid value {value!r}.")
    return value


def _int(value, path, minimum, maximum, required=True, default=None):
    if value is None or value == "":
        if required and default is None:
            raise _error(path, "This field is required.")
        return default
    if isinstance(value, bool):
        raise _error(path, "Must be a number.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise _error(path, "Must be a number.")
    if isinstance(value, float) and value != number:
        raise _error(path, "Must be a whole number.")
    if not minimum <= number <= maximum:
        raise _error(path, f"Must be between {minimum} and {maximum}.")
    return number


def _bool(value, path, default=False):
    if value is None:
        return default
    if not isinstance(value, bool):
        raise _error(path, "Must be true or false.")
    return value


def _text(value, path, max_length, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise _error(path, "Must be text.")
    value = value.strip()
    if required and not value:
        raise _error(path, "This field is required.")
    if len(value) > max_length:
        raise _error(path, f"At most {max_length} characters.")
    return value


def _repositories(value, path):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > R.MAX_IDS:
        raise _error(path, f"Must be a list of at most {R.MAX_IDS} repositories.")
    result = []
    for item in value:
        if not isinstance(item, str) or not REPOSITORY_RE.match(item.strip()):
            raise _error(path, "Repositories must look like owner/repo.")
        item = item.strip()
        if item.lower() not in {r.lower() for r in result}:
            result.append(item)
    return result


def _dict(value, path):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _error(path, "Must be an object.")
    return value


# --------------------------------------------------------------------------------------------------------------
# Trigger
# --------------------------------------------------------------------------------------------------------------


def validate_schedule(value, path="trigger.config.schedule"):
    value = _dict(value, path)
    if not value:
        raise _error(path, "This field is required.")
    frequency = _choice(value.get("frequency"), R.SCHEDULE_FREQUENCIES, f"{path}.frequency")
    time_value = value.get("time")
    if not isinstance(time_value, str) or not TIME_RE.match(time_value):
        raise _error(f"{path}.time", "Must be HH:MM (24h).")
    weekdays = value.get("weekdays") or []
    if not isinstance(weekdays, list) or any(isinstance(d, bool) or not isinstance(d, int) for d in weekdays):
        raise _error(f"{path}.weekdays", "Must be a list of days 0 (Monday) to 6 (Sunday).")
    if any(not 0 <= d <= 6 for d in weekdays):
        raise _error(f"{path}.weekdays", "Must be a list of days 0 (Monday) to 6 (Sunday).")
    weekdays = sorted(set(weekdays))
    if frequency == "weekly" and not weekdays:
        raise _error(f"{path}.weekdays", "Pick at least one day for a weekly schedule.")
    return {"frequency": frequency, "time": time_value, "weekdays": weekdays}


def validate_trigger(value, scope):
    value = _dict(value, "trigger")
    trigger_type = value.get("type")
    if trigger_type not in R.TRIGGERS:
        raise _error("trigger.type", "Unknown trigger type.")
    config = _dict(value.get("config"), "trigger.config")
    path = "trigger.config"
    normalized = {}
    if trigger_type == R.T_WORK_ITEM_UPDATED:
        normalized["fields"] = _choices(config.get("fields"), R.WORK_ITEM_FIELDS, f"{path}.fields")
    elif trigger_type == R.T_STATE_CHANGED:
        normalized["from_states"] = _ids(scope, R.KIND_STATES, config.get("from_states"), f"{path}.from_states")
        normalized["from_groups"] = _choices(config.get("from_groups"), R.STATE_GROUPS, f"{path}.from_groups")
        normalized["to_states"] = _ids(scope, R.KIND_STATES, config.get("to_states"), f"{path}.to_states")
        normalized["to_groups"] = _choices(config.get("to_groups"), R.STATE_GROUPS, f"{path}.to_groups")
    elif trigger_type == R.T_DUE_DATE_APPROACHING:
        normalized["days_before"] = _int(config.get("days_before"), f"{path}.days_before", 0, R.MAX_DAYS, default=1)
    elif trigger_type == R.T_SCHEDULED:
        normalized["schedule"] = validate_schedule(config.get("schedule"))
    elif trigger_type in R.GITHUB_TRIGGERS:
        normalized["repositories"] = _repositories(config.get("repositories"), f"{path}.repositories")
    return {"type": trigger_type, "config": normalized}


# --------------------------------------------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------------------------------------------


def _condition_value(scope, field_name, operator, kind, value, path):
    if kind == R.KIND_NONE:
        return None
    if kind in (R.KIND_STATES, R.KIND_LABELS, R.KIND_CYCLES, R.KIND_MODULES, R.KIND_USERS):
        return _ids(scope, kind, value, path, required=True)
    if kind == R.KIND_STATE_GROUPS:
        return _choices(value, R.STATE_GROUPS, path, required=True)
    if kind == R.KIND_PRIORITIES:
        return _choices(value, R.PRIORITIES, path, required=True)
    if kind == R.KIND_NUMBER:
        return _int(value, path, 0, R.MAX_DAYS)
    if kind == R.KIND_TEXT:
        if field_name == "github_base_branch":
            text = _text(value, path, R.MAX_TEXT_LENGTH, required=True)
            if not BRANCH_RE.match(text):
                raise _error(path, "Invalid branch name.")
            return text
        return _text(value, path, R.MAX_TEXT_LENGTH, required=True)
    if kind == R.KIND_GITHUB_REPOSITORIES:
        repositories = _repositories(value, path)
        if not repositories:
            raise _error(path, "At least one value is required.")
        return repositories
    raise _error(path, "Unsupported value.")  # pragma: no cover


def validate_conditions(value, scope, trigger_type):
    if value is None:
        return {"match": "all", "items": []}
    value = _dict(value, "conditions")
    match = _choice(value.get("match"), ("all", "any"), "conditions.match", default="all")
    items = value.get("items") or []
    if not isinstance(items, list):
        raise _error("conditions.items", "Must be a list.")
    if len(items) > R.MAX_CONDITIONS:
        raise _error("conditions.items", f"At most {R.MAX_CONDITIONS} conditions.")
    normalized = []
    for index, item in enumerate(items):
        path = f"conditions.items.{index}"
        item = _dict(item, path)
        field_name = item.get("field")
        condition = R.CONDITIONS.get(field_name)
        if condition is None:
            raise _error(f"{path}.field", "Unknown condition field.")
        if condition.triggers is not None and trigger_type not in condition.triggers:
            raise _error(f"{path}.field", "This condition is not available for the trigger.")
        operator = item.get("operator")
        if operator not in condition.operators:
            raise _error(f"{path}.operator", "Unknown operator for this field.")
        kind = condition.operators[operator]
        normalized.append(
            {
                "field": field_name,
                "operator": operator,
                "value": _condition_value(scope, field_name, operator, kind, item.get("value"), f"{path}.value"),
            }
        )
    return {"match": match, "items": normalized}


# --------------------------------------------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------------------------------------------


def validate_outgoing_url(url, path, request_host=None):
    """The same SSRF and loop-back rules as outgoing webhooks (``plane.app.serializers.webhook``)."""
    url = _text(url, path, R.MAX_URL_LENGTH, required=True)
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise _error(path, "Invalid URL. Only HTTP and HTTPS are allowed.")
    if parsed.netloc in ("localhost", "127.0.0.1"):
        raise _error(path, "Local URLs are not allowed.")
    try:
        validate_url(url, allowed_ips=settings.WEBHOOK_ALLOWED_IPS, allowed_hosts=settings.WEBHOOK_ALLOWED_HOSTS)
    except ValueError as e:
        logger.warning("Automation webhook URL validation failed for %s: %s", url, e)
        raise _error(path, "Invalid or disallowed webhook URL.")
    hostname = (parsed.hostname or "").rstrip(".").lower()
    if hostname in settings.WEBHOOK_ALLOWED_HOSTS:
        return url
    disallowed = list(settings.WEBHOOK_DISALLOWED_DOMAINS)
    if request_host:
        disallowed.append(request_host.split(":")[0].rstrip(".").lower())
    if any(hostname == domain or hostname.endswith("." + domain) for domain in disallowed):
        raise _error(path, "URL domain or its subdomain is not allowed.")
    return url


def _state_target(scope, config, path, is_workspace_rule):
    state_id = _one_id(scope, R.KIND_STATES, config.get("state_id"), f"{path}.state_id")
    state_group = _choice(config.get("state_group"), R.STATE_GROUPS, f"{path}.state_group", required=False)
    if state_id and state_group:
        raise _error(path, "Use either state_id or state_group.")
    if not state_id and not state_group:
        raise _error(f"{path}.state_id", "This field is required.")
    if state_group and not is_workspace_rule:
        raise _error(f"{path}.state_group", "Project rules move to a state of the project (state_id).")
    return {"state_id": state_id} if state_id else {"state_group": state_group}


def validate_action(value, scope, index, request_host=None, previous_actions=None):
    path = f"actions.{index}"
    value = _dict(value, path)
    action_type = value.get("type")
    if action_type not in R.ACTIONS:
        raise _error(f"{path}.type", "Unknown action type.")
    config = _dict(value.get("config"), f"{path}.config")
    cpath = f"{path}.config"
    is_workspace_rule = scope.project is None

    if action_type in (R.A_SET_STATE, R.A_SET_PARENT_STATE):
        normalized = _state_target(scope, config, cpath, is_workspace_rule)
    elif action_type == R.A_SET_PRIORITY:
        normalized = {"priority": _choice(config.get("priority"), R.PRIORITIES, f"{cpath}.priority")}
    elif action_type == R.A_ASSIGN:
        normalized = {
            "mode": _choice(config.get("mode"), ("add", "set"), f"{cpath}.mode", default="add"),
            "user_ids": _ids(scope, R.KIND_USERS, config.get("user_ids"), f"{cpath}.user_ids"),
            "include": _choices(config.get("include"), R.ASSIGN_INCLUDE, f"{cpath}.include"),
        }
        if not normalized["user_ids"] and not normalized["include"] and normalized["mode"] == "add":
            raise _error(f"{cpath}.user_ids", "Pick at least one user.")
    elif action_type == R.A_UNASSIGN:
        normalized = {
            "user_ids": _ids(scope, R.KIND_USERS, config.get("user_ids"), f"{cpath}.user_ids"),
            "all": _bool(config.get("all"), f"{cpath}.all"),
        }
        if not normalized["all"] and not normalized["user_ids"]:
            raise _error(f"{cpath}.user_ids", "Pick at least one user or unassign everyone.")
    elif action_type in (R.A_ADD_LABELS, R.A_REMOVE_LABELS):
        normalized = {"label_ids": _ids(scope, R.KIND_LABELS, config.get("label_ids"), f"{cpath}.label_ids", True)}
    elif action_type == R.A_SET_DATE:
        normalized = {
            "field": _choice(config.get("field"), ("start_date", "target_date"), f"{cpath}.field"),
            "mode": _choice(config.get("mode"), R.DATE_MODES, f"{cpath}.mode"),
        }
        if normalized["mode"] == "absolute":
            raw = config.get("date")
            try:
                normalized["date"] = date.fromisoformat(raw).isoformat() if isinstance(raw, str) else None
            except ValueError:
                normalized["date"] = None
            if not normalized["date"]:
                raise _error(f"{cpath}.date", "Must be a date (YYYY-MM-DD).")
        elif normalized["mode"] == "relative":
            normalized["days"] = _int(config.get("days"), f"{cpath}.days", -R.MAX_DAYS, R.MAX_DAYS)
    elif action_type == R.A_ADD_TO_CYCLE:
        cycle_id = config.get("cycle_id")
        if cycle_id == R.ACTIVE_CYCLE:
            normalized = {"cycle_id": R.ACTIVE_CYCLE}
        else:
            normalized = {"cycle_id": _one_id(scope, R.KIND_CYCLES, cycle_id, f"{cpath}.cycle_id")}
            if not normalized["cycle_id"]:
                raise _error(f"{cpath}.cycle_id", "This field is required.")
    elif action_type == R.A_ADD_TO_MODULE:
        normalized = {"module_ids": _ids(scope, R.KIND_MODULES, config.get("module_ids"), f"{cpath}.module_ids", True)}
    elif action_type == R.A_ADD_COMMENT:
        normalized = {"body": _text(config.get("body"), f"{cpath}.body", R.MAX_COMMENT_TEMPLATE_LENGTH, True)}
    elif action_type == R.A_CREATE_SUB_WORK_ITEM:
        normalized = {
            "title": _text(config.get("title"), f"{cpath}.title", R.MAX_TITLE_TEMPLATE_LENGTH, True),
            "state_id": _one_id(scope, R.KIND_STATES, config.get("state_id"), f"{cpath}.state_id"),
            "priority": _choice(config.get("priority"), R.PRIORITIES, f"{cpath}.priority", required=False),
            "assignee_ids": _ids(scope, R.KIND_USERS, config.get("assignee_ids"), f"{cpath}.assignee_ids"),
        }
    elif action_type == R.A_NOTIFY:
        normalized = {
            "recipients": _choices(config.get("recipients"), R.NOTIFY_RECIPIENTS, f"{cpath}.recipients"),
            "user_ids": _ids(scope, R.KIND_USERS, config.get("user_ids"), f"{cpath}.user_ids"),
            "message": _text(config.get("message"), f"{cpath}.message", R.MAX_MESSAGE_TEMPLATE_LENGTH, True),
        }
        if not normalized["recipients"] and not normalized["user_ids"]:
            raise _error(f"{cpath}.recipients", "Pick at least one recipient.")
    elif action_type == R.A_SEND_WEBHOOK:
        url = validate_outgoing_url(config.get("url"), f"{cpath}.url", request_host)
        secret = config.get("secret")
        if secret == SECRET_MASK:
            secret = _previous_secret(previous_actions, url)
        normalized = {
            "url": url,
            "secret": _text(secret, f"{cpath}.secret", R.MAX_SECRET_LENGTH),
            "include_work_item": _bool(config.get("include_work_item"), f"{cpath}.include_work_item", True),
        }
    else:  # pragma: no cover
        raise _error(f"{path}.type", "Unknown action type.")
    return {"type": action_type, "config": normalized}


# send_webhook secrets are shown to rule editors only; readers get this mask. Sending the mask back keeps the
# stored secret (of the rule's send_webhook action with the same URL).
SECRET_MASK = "********"


def _previous_secret(previous_actions, url):
    for action in previous_actions or []:
        if action.get("type") == R.A_SEND_WEBHOOK and (action.get("config") or {}).get("url") == url:
            return (action.get("config") or {}).get("secret") or ""
    return ""


def validate_actions(value, scope, request_host=None, previous_actions=None):
    if value is None:
        return []
    if not isinstance(value, list):
        raise _error("actions", "Must be a list.")
    if len(value) > R.MAX_ACTIONS:
        raise _error("actions", f"At most {R.MAX_ACTIONS} actions.")
    return [
        validate_action(action, scope, index, request_host=request_host, previous_actions=previous_actions)
        for index, action in enumerate(value)
    ]
