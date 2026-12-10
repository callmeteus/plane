# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Trigger configuration matching and rule conditions.

``matches(conditions, ctx)`` evaluates the conditions against one work item (``items.snapshot``) and event.
``to_q(conditions, today)`` turns them into a queryset filter for the scheduler, which selects the work items a
``scheduled`` / ``due_date_approaching`` rule runs on; the engine still evaluates ``matches`` on every selected
item, so both must agree (``tests/unit/utils/test_automation_conditions.py`` checks it).
"""

# Python imports
from datetime import timedelta
from functools import reduce

# Django imports
from django.db.models import Exists, OuterRef, Q

# Module imports
from plane.db.models import CycleIssue, IssueAssignee, IssueLabel, ModuleIssue, State
from plane.utils.automation import registry as R
from plane.utils.automation.items import parse_date

ORIGIN_USER = "user"
ORIGIN_AUTOMATION = "automation"
# changes imported by a plugin (plane.plugins.importer); the actor is the plugin's bot user
ORIGIN_INTEGRATION = "integration"
# scheduler / due date events: nobody acted
ORIGIN_SYSTEM = "system"


class ConditionContext:
    """What conditions look at: the work item snapshot, its state group, the event and today's date."""

    def __init__(self, item, state_group, event, today):
        self.item = item
        self.state_group = state_group
        self.event = event
        self.today = today


# --------------------------------------------------------------------------------------------------------------
# Trigger configuration
# --------------------------------------------------------------------------------------------------------------


def _state_group(state_id):
    if not state_id:
        return None
    return State.all_state_objects.filter(pk=state_id).values_list("group", flat=True).first()


def trigger_matches(rule, event, trigger_type):
    """Whether the event satisfies the rule's trigger configuration (empty lists = any)."""
    config = rule.trigger_config or {}
    changes = event.get("changes") or {}
    if trigger_type == R.T_WORK_ITEM_UPDATED:
        changed = [field for field in changes if field in R.WORK_ITEM_FIELDS]
        wanted = config.get("fields") or []
        if not changed:
            return False
        return not wanted or any(field in wanted for field in changed)
    if trigger_type == R.T_STATE_CHANGED:
        change = changes.get("state") or {}
        old, new = change.get("old"), change.get("new")
        return _side_matches(old, config.get("from_states"), config.get("from_groups")) and _side_matches(
            new, config.get("to_states"), config.get("to_groups")
        )
    if trigger_type in R.GITHUB_TRIGGERS:
        repositories = [r.lower() for r in (config.get("repositories") or [])]
        repository = ((event.get("github") or {}).get("repository") or "").lower()
        return not repositories or repository in repositories
    return True


def _side_matches(state_id, states, groups):
    """One side (from / to) of a state change: any when both lists are empty, else the state is listed OR its
    group is listed."""
    states = [str(s) for s in (states or [])]
    groups = groups or []
    if not states and not groups:
        return True
    if state_id and str(state_id) in states:
        return True
    return bool(groups) and _state_group(state_id) in groups


# --------------------------------------------------------------------------------------------------------------
# Conditions (Python)
# --------------------------------------------------------------------------------------------------------------


def _ids(value):
    return {str(v) for v in (value or [])}


def _date_condition(value, operator, condition_value, ctx):
    day = parse_date(value)
    today = ctx.today
    if operator == "is_empty":
        return day is None
    if operator == "is_not_empty":
        return day is not None
    if day is None:
        return False
    if operator == "overdue":
        return day < today and ctx.state_group not in R.CLOSED_STATE_GROUPS
    if operator == "before_today":
        return day < today
    if operator == "after_today":
        return day > today
    if operator == "within_next_days":
        return today <= day <= today + timedelta(days=int(condition_value or 0))
    return False


def evaluate(condition, ctx):
    field = condition.get("field")
    operator = condition.get("operator")
    value = condition.get("value")
    item = ctx.item
    event = ctx.event or {}

    if field == "state":
        result = str(item.get("state_id")) in _ids(value)
        return result if operator == "in" else not result
    if field == "state_group":
        result = ctx.state_group in (value or [])
        return result if operator == "in" else not result
    if field == "priority":
        result = item.get("priority") in (value or [])
        return result if operator == "in" else not result
    if field in ("assignees", "labels"):
        current = _ids(item.get("assignee_ids" if field == "assignees" else "label_ids"))
        wanted = _ids(value)
        if operator == "is_empty":
            return not current
        if operator == "is_not_empty":
            return bool(current)
        if operator == "contains_any":
            return bool(current & wanted)
        if operator == "contains_all":
            return wanted <= current
        if operator == "contains_none":
            return not current & wanted
        return False
    if field == "cycle":
        cycle_id = item.get("cycle_id")
        if operator == "is_empty":
            return not cycle_id
        if operator == "is_not_empty":
            return bool(cycle_id)
        return bool(cycle_id) and str(cycle_id) in _ids(value)
    if field == "module":
        modules = _ids(item.get("module_ids"))
        if operator == "is_empty":
            return not modules
        if operator == "is_not_empty":
            return bool(modules)
        return bool(modules & _ids(value))
    if field == "parent":
        return (not item.get("parent_id")) if operator == "is_empty" else bool(item.get("parent_id"))
    if field in ("start_date", "target_date"):
        return _date_condition(item.get(field), operator, value, ctx)
    if field == "created_by":
        return bool(item.get("created_by")) and str(item.get("created_by")) in _ids(value)
    if field == "title":
        result = str(value or "").lower() in (item.get("name") or "").lower()
        return result if operator == "contains" else not result
    if field == "actor":
        is_automation = event.get("origin") == ORIGIN_AUTOMATION
        if operator == "is_automation":
            return is_automation
        if operator == "is_not_automation":
            return not is_automation
        actor_id = event.get("actor_id")
        return bool(actor_id) and not is_automation and str(actor_id) in _ids(value)
    if field == "github_repository":
        repository = ((event.get("github") or {}).get("repository") or "").lower()
        return bool(repository) and repository in {str(v).lower() for v in (value or [])}
    if field == "github_base_branch":
        return bool(value) and (event.get("github") or {}).get("base_branch") == value
    return False


def matches(conditions, ctx):
    items = (conditions or {}).get("items") or []
    if not items:
        return True
    results = (evaluate(condition, ctx) for condition in items)
    if (conditions or {}).get("match") == "any":
        return any(results)
    return all(results)


# --------------------------------------------------------------------------------------------------------------
# Conditions (queryset filter for the scheduler)
# --------------------------------------------------------------------------------------------------------------


def _exists(model, **filters):
    return Exists(model.objects.filter(issue_id=OuterRef("pk"), **filters))


def condition_q(condition, today):
    """A ``Q`` / expression for one condition, or None when it can't be expressed (event-only fields)."""
    field = condition.get("field")
    operator = condition.get("operator")
    value = condition.get("value")

    def negate_if(q, negative):
        return ~q if negative else q

    if field == "state":
        return negate_if(Q(state_id__in=list(_ids(value))), operator == "not_in")
    if field == "state_group":
        return negate_if(Q(state__group__in=list(value or [])), operator == "not_in")
    if field == "priority":
        return negate_if(Q(priority__in=list(value or [])), operator == "not_in")
    if field in ("assignees", "labels"):
        model, key = (IssueAssignee, "assignee_id") if field == "assignees" else (IssueLabel, "label_id")
        if operator == "is_empty":
            return ~Q(_exists(model))
        if operator == "is_not_empty":
            return Q(_exists(model))
        ids = list(_ids(value))
        if operator == "contains_any":
            return Q(_exists(model, **{f"{key}__in": ids}))
        if operator == "contains_none":
            return ~Q(_exists(model, **{f"{key}__in": ids}))
        if operator == "contains_all":
            return reduce(lambda a, b: a & b, [Q(_exists(model, **{key: i})) for i in ids], Q())
    if field == "cycle":
        if operator == "is_empty":
            return ~Q(_exists(CycleIssue))
        if operator == "is_not_empty":
            return Q(_exists(CycleIssue))
        return Q(_exists(CycleIssue, cycle_id__in=list(_ids(value))))
    if field == "module":
        filters = {"module__archived_at__isnull": True}
        if operator == "is_empty":
            return ~Q(_exists(ModuleIssue, **filters))
        if operator == "is_not_empty":
            return Q(_exists(ModuleIssue, **filters))
        return Q(_exists(ModuleIssue, module_id__in=list(_ids(value)), **filters))
    if field == "parent":
        return Q(parent__isnull=operator == "is_empty")
    if field in ("start_date", "target_date"):
        if operator == "is_empty":
            return Q(**{f"{field}__isnull": True})
        if operator == "is_not_empty":
            return Q(**{f"{field}__isnull": False})
        if operator == "overdue":
            return Q(**{f"{field}__lt": today}) & ~Q(state__group__in=list(R.CLOSED_STATE_GROUPS))
        if operator == "before_today":
            return Q(**{f"{field}__lt": today})
        if operator == "after_today":
            return Q(**{f"{field}__gt": today})
        if operator == "within_next_days":
            return Q(**{f"{field}__gte": today, f"{field}__lte": today + timedelta(days=int(value or 0))})
    if field == "created_by":
        return Q(created_by_id__in=list(_ids(value)))
    if field == "title":
        return negate_if(Q(name__icontains=str(value or "")), operator == "not_contains")
    return None


def to_q(conditions, today):
    """Queryset filter for the conditions. Conditions on the event (actor, GitHub) can't be expressed: with
    ``match="all"`` they are left to ``matches``; with ``match="any"`` nothing can be pre-filtered."""
    items = (conditions or {}).get("items") or []
    if not items:
        return Q()
    parts = [condition_q(condition, today) for condition in items]
    if (conditions or {}).get("match") == "any":
        if any(part is None for part in parts):
            return Q()
        return reduce(lambda a, b: a | b, parts)
    return reduce(lambda a, b: a & b, [part for part in parts if part is not None], Q())
