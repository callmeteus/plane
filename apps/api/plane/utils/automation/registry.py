# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The single source of truth for what an automation rule can contain.

The catalog endpoint (what the rule editor can build), the rule validator (``plane.utils.automation.validation``)
and the engine all read the definitions below, so a trigger / condition / action exists everywhere or nowhere.
Labels are never sent: the frontend translates types, fields and operators by key.
"""

# Python imports
from dataclasses import dataclass, field
from typing import Optional

# --------------------------------------------------------------------------------------------------------------
# Value kinds
# --------------------------------------------------------------------------------------------------------------

KIND_STATES = "states"
KIND_STATE_GROUPS = "state_groups"
KIND_PRIORITIES = "priorities"
KIND_USERS = "users"
KIND_LABELS = "labels"
KIND_CYCLES = "cycles"
KIND_MODULES = "modules"
KIND_PROJECTS = "projects"
KIND_GITHUB_REPOSITORIES = "github_repositories"
KIND_FIELDS = "fields"
KIND_NUMBER = "number"
KIND_TEXT = "text"
KIND_TEMPLATE = "template"
KIND_URL = "url"
KIND_SCHEDULE = "schedule"
KIND_DATE_MODE = "date_mode"
KIND_NONE = "none"

VALUE_KINDS = (
    KIND_STATES,
    KIND_STATE_GROUPS,
    KIND_PRIORITIES,
    KIND_USERS,
    KIND_LABELS,
    KIND_CYCLES,
    KIND_MODULES,
    KIND_PROJECTS,
    KIND_GITHUB_REPOSITORIES,
    KIND_FIELDS,
    KIND_NUMBER,
    KIND_TEXT,
    KIND_TEMPLATE,
    KIND_URL,
    KIND_SCHEDULE,
    KIND_DATE_MODE,
    KIND_NONE,
)

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
CLOSED_STATE_GROUPS = ("completed", "cancelled")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
# fields of work_item_updated (and of the "fields" value kind)
WORK_ITEM_FIELDS = (
    "state",
    "priority",
    "assignees",
    "labels",
    "start_date",
    "target_date",
    "cycle",
    "module",
    "parent",
    "estimate",
    "name",
    "description",
)
DATE_MODES = ("clear", "absolute", "relative")
SCHEDULE_FREQUENCIES = ("hourly", "daily", "weekly")

# Limits (validation)
MAX_NAME_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 2000
MAX_CONDITIONS = 30
MAX_ACTIONS = 20
MAX_IDS = 100
MAX_TEXT_LENGTH = 255
MAX_TITLE_TEMPLATE_LENGTH = 255
MAX_COMMENT_TEMPLATE_LENGTH = 5000
MAX_MESSAGE_TEMPLATE_LENGTH = 1000
MAX_URL_LENGTH = 1024
MAX_SECRET_LENGTH = 255
MAX_DAYS = 365

# Engine limits
MAX_DEPTH = 5
SCHEDULED_ITEMS_CAP = 200


@dataclass(frozen=True)
class Field:
    key: str
    kind: str
    required: bool = False
    options: Optional[tuple] = None
    # list of values (ids / options) instead of a single value
    many: bool = False

    def describe(self):
        data = {"key": self.key, "kind": self.kind, "required": self.required}
        if self.options is not None:
            data["options"] = [{"value": value, "label": value} for value in self.options]
        return data


def _options(*values):
    return tuple(values)


# --------------------------------------------------------------------------------------------------------------
# Triggers
# --------------------------------------------------------------------------------------------------------------

GROUP_WORK_ITEM = "work_item"
GROUP_SCHEDULE = "schedule"
GROUP_MANUAL = "manual"
GROUP_GITHUB = "github"

T_WORK_ITEM_CREATED = "work_item_created"
T_WORK_ITEM_UPDATED = "work_item_updated"
T_STATE_CHANGED = "state_changed"
T_COMMENT_CREATED = "comment_created"
T_SUB_WORK_ITEMS_COMPLETED = "sub_work_items_completed"
T_DUE_DATE_APPROACHING = "due_date_approaching"
T_SCHEDULED = "scheduled"
T_MANUAL = "manual"
T_GITHUB_BRANCH_CREATED = "github_branch_created"
T_GITHUB_COMMIT_PUSHED = "github_commit_pushed"
T_GITHUB_PULL_REQUEST_OPENED = "github_pull_request_opened"
T_GITHUB_PULL_REQUEST_DRAFT = "github_pull_request_draft"
T_GITHUB_PULL_REQUEST_READY_FOR_REVIEW = "github_pull_request_ready_for_review"
T_GITHUB_PULL_REQUEST_MERGED = "github_pull_request_merged"
T_GITHUB_PULL_REQUEST_CLOSED = "github_pull_request_closed"
T_GITHUB_PULL_REQUEST_REOPENED = "github_pull_request_reopened"


@dataclass(frozen=True)
class Trigger:
    type: str
    group: str
    config_fields: tuple = field(default_factory=tuple)

    def describe(self):
        return {"type": self.type, "group": self.group, "config_fields": [f.describe() for f in self.config_fields]}


_REPOSITORIES = Field("repositories", KIND_GITHUB_REPOSITORIES, many=True)

TRIGGERS = {
    trigger.type: trigger
    for trigger in (
        Trigger(T_WORK_ITEM_CREATED, GROUP_WORK_ITEM),
        Trigger(
            T_WORK_ITEM_UPDATED,
            GROUP_WORK_ITEM,
            (Field("fields", KIND_FIELDS, options=WORK_ITEM_FIELDS, many=True),),
        ),
        Trigger(
            T_STATE_CHANGED,
            GROUP_WORK_ITEM,
            (
                Field("from_states", KIND_STATES, many=True),
                Field("from_groups", KIND_STATE_GROUPS, options=STATE_GROUPS, many=True),
                Field("to_states", KIND_STATES, many=True),
                Field("to_groups", KIND_STATE_GROUPS, options=STATE_GROUPS, many=True),
            ),
        ),
        Trigger(T_COMMENT_CREATED, GROUP_WORK_ITEM),
        Trigger(T_SUB_WORK_ITEMS_COMPLETED, GROUP_WORK_ITEM),
        Trigger(T_DUE_DATE_APPROACHING, GROUP_SCHEDULE, (Field("days_before", KIND_NUMBER, required=True),)),
        Trigger(T_SCHEDULED, GROUP_SCHEDULE, (Field("schedule", KIND_SCHEDULE, required=True),)),
        Trigger(T_MANUAL, GROUP_MANUAL),
        Trigger(T_GITHUB_BRANCH_CREATED, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_COMMIT_PUSHED, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_OPENED, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_DRAFT, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_READY_FOR_REVIEW, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_MERGED, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_CLOSED, GROUP_GITHUB, (_REPOSITORIES,)),
        Trigger(T_GITHUB_PULL_REQUEST_REOPENED, GROUP_GITHUB, (_REPOSITORIES,)),
    )
}

GITHUB_TRIGGERS = frozenset(t for t, trigger in TRIGGERS.items() if trigger.group == GROUP_GITHUB)
GITHUB_PULL_REQUEST_TRIGGERS = frozenset(t for t in GITHUB_TRIGGERS if "_pull_request_" in t)
# triggers fired by work item events (activities)
EVENT_TRIGGERS = frozenset(
    {T_WORK_ITEM_CREATED, T_WORK_ITEM_UPDATED, T_STATE_CHANGED, T_COMMENT_CREATED, T_SUB_WORK_ITEMS_COMPLETED}
)
# triggers run by the scheduler (they use next_run_at)
SCHEDULER_TRIGGERS = frozenset({T_SCHEDULED, T_DUE_DATE_APPROACHING})

# --------------------------------------------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Condition:
    field: str
    # operator -> value kind
    operators: dict
    # restricted to these trigger types (None = any)
    triggers: Optional[frozenset] = None
    # value kinds whose value is a list
    options: Optional[tuple] = None

    def describe(self):
        return {
            "field": self.field,
            "operators": [{"operator": op, "value": kind} for op, kind in self.operators.items()],
        }


_DATE_OPERATORS = {
    "is_empty": KIND_NONE,
    "is_not_empty": KIND_NONE,
    "overdue": KIND_NONE,
    "before_today": KIND_NONE,
    "after_today": KIND_NONE,
    "within_next_days": KIND_NUMBER,
}

CONDITIONS = {
    condition.field: condition
    for condition in (
        Condition("state", {"in": KIND_STATES, "not_in": KIND_STATES}),
        Condition("state_group", {"in": KIND_STATE_GROUPS, "not_in": KIND_STATE_GROUPS}, options=STATE_GROUPS),
        Condition("priority", {"in": KIND_PRIORITIES, "not_in": KIND_PRIORITIES}, options=PRIORITIES),
        Condition(
            "assignees",
            {
                "contains_any": KIND_USERS,
                "contains_none": KIND_USERS,
                "is_empty": KIND_NONE,
                "is_not_empty": KIND_NONE,
            },
        ),
        Condition(
            "labels",
            {
                "contains_any": KIND_LABELS,
                "contains_all": KIND_LABELS,
                "contains_none": KIND_LABELS,
                "is_empty": KIND_NONE,
                "is_not_empty": KIND_NONE,
            },
        ),
        Condition("cycle", {"in": KIND_CYCLES, "is_empty": KIND_NONE, "is_not_empty": KIND_NONE}),
        Condition("module", {"in": KIND_MODULES, "is_empty": KIND_NONE, "is_not_empty": KIND_NONE}),
        Condition("parent", {"is_empty": KIND_NONE, "is_not_empty": KIND_NONE}),
        Condition("start_date", dict(_DATE_OPERATORS)),
        Condition("target_date", dict(_DATE_OPERATORS)),
        Condition("created_by", {"in": KIND_USERS}),
        Condition("title", {"contains": KIND_TEXT, "not_contains": KIND_TEXT}),
        Condition("actor", {"is_automation": KIND_NONE, "is_not_automation": KIND_NONE, "in": KIND_USERS}),
        Condition("github_repository", {"in": KIND_GITHUB_REPOSITORIES}, triggers=GITHUB_TRIGGERS),
        Condition("github_base_branch", {"equals": KIND_TEXT}, triggers=GITHUB_PULL_REQUEST_TRIGGERS),
    )
}

# --------------------------------------------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------------------------------------------

A_SET_STATE = "set_state"
A_SET_PRIORITY = "set_priority"
A_ASSIGN = "assign"
A_UNASSIGN = "unassign"
A_ADD_LABELS = "add_labels"
A_REMOVE_LABELS = "remove_labels"
A_SET_DATE = "set_date"
A_ADD_TO_CYCLE = "add_to_cycle"
A_ADD_TO_MODULE = "add_to_module"
A_ADD_COMMENT = "add_comment"
A_CREATE_SUB_WORK_ITEM = "create_sub_work_item"
A_SET_PARENT_STATE = "set_parent_state"
A_NOTIFY = "notify"
A_SEND_WEBHOOK = "send_webhook"


@dataclass(frozen=True)
class Action:
    type: str
    config_fields: tuple = field(default_factory=tuple)

    def describe(self):
        return {"type": self.type, "config_fields": [f.describe() for f in self.config_fields]}


ASSIGN_INCLUDE = ("creator", "actor")
NOTIFY_RECIPIENTS = ("assignees", "creator", "subscribers")
ACTIVE_CYCLE = "active"

ACTIONS = {
    action.type: action
    for action in (
        # project rules: state_id; workspace rules: state_id (of the item's project) or state_group
        Action(
            A_SET_STATE, (Field("state_id", KIND_STATES), Field("state_group", KIND_STATE_GROUPS, options=STATE_GROUPS))
        ),
        Action(A_SET_PRIORITY, (Field("priority", KIND_PRIORITIES, required=True, options=PRIORITIES),)),
        Action(
            A_ASSIGN,
            (
                Field("mode", KIND_TEXT, required=True, options=("add", "set")),
                Field("user_ids", KIND_USERS, many=True),
                Field("include", KIND_TEXT, options=ASSIGN_INCLUDE, many=True),
            ),
        ),
        Action(A_UNASSIGN, (Field("user_ids", KIND_USERS, many=True), Field("all", KIND_NONE))),
        Action(A_ADD_LABELS, (Field("label_ids", KIND_LABELS, required=True, many=True),)),
        Action(A_REMOVE_LABELS, (Field("label_ids", KIND_LABELS, required=True, many=True),)),
        Action(
            A_SET_DATE,
            (
                Field("field", KIND_FIELDS, required=True, options=("start_date", "target_date")),
                Field("mode", KIND_DATE_MODE, required=True, options=DATE_MODES),
                Field("date", KIND_TEXT),
                Field("days", KIND_NUMBER),
            ),
        ),
        Action(A_ADD_TO_CYCLE, (Field("cycle_id", KIND_CYCLES, required=True, options=(ACTIVE_CYCLE,)),)),
        Action(A_ADD_TO_MODULE, (Field("module_ids", KIND_MODULES, required=True, many=True),)),
        Action(A_ADD_COMMENT, (Field("body", KIND_TEMPLATE, required=True),)),
        Action(
            A_CREATE_SUB_WORK_ITEM,
            (
                Field("title", KIND_TEMPLATE, required=True),
                Field("state_id", KIND_STATES),
                Field("priority", KIND_PRIORITIES, options=PRIORITIES),
                Field("assignee_ids", KIND_USERS, many=True),
            ),
        ),
        Action(
            A_SET_PARENT_STATE,
            (Field("state_id", KIND_STATES), Field("state_group", KIND_STATE_GROUPS, options=STATE_GROUPS)),
        ),
        Action(
            A_NOTIFY,
            (
                Field("recipients", KIND_TEXT, options=NOTIFY_RECIPIENTS, many=True),
                Field("user_ids", KIND_USERS, many=True),
                Field("message", KIND_TEMPLATE, required=True),
            ),
        ),
        Action(
            A_SEND_WEBHOOK,
            (
                Field("url", KIND_URL, required=True),
                Field("secret", KIND_TEXT),
                Field("include_work_item", KIND_NONE),
            ),
        ),
    )
}

# --------------------------------------------------------------------------------------------------------------
# Smart values
# --------------------------------------------------------------------------------------------------------------

SMART_VALUES = (
    "work_item.key",
    "work_item.title",
    "work_item.url",
    "work_item.state",
    "work_item.priority",
    "work_item.assignees",
    "project.name",
    "actor.name",
    "rule.name",
    "event.url",
    "event.title",
    "event.branch",
    "today",
)


def catalog():
    """What the rule editor can build (``GET /api/workspaces/<slug>/automations/catalog/``)."""
    return {
        "triggers": [trigger.describe() for trigger in TRIGGERS.values()],
        "conditions": [condition.describe() for condition in CONDITIONS.values()],
        "actions": [action.describe() for action in ACTIONS.values()],
        "smart_values": list(SMART_VALUES),
    }
