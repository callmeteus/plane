# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Automation rules and runs: request validation and the JSON the API returns.

Validation of the trigger / conditions / actions documents lives in ``plane.utils.automation.validation`` (built
on the registry, like the engine); this serializer handles the plain fields and the scope.
"""

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import AutomationRule
from plane.utils.automation import registry as R
from plane.utils.automation.validation import (
    SECRET_MASK,
    Scope,
    validate_actions,
    validate_conditions,
    validate_trigger,
)


class AutomationRuleWriteSerializer(serializers.Serializer):
    """Create / update a rule. Context: ``workspace``, ``project`` (None for workspace rules), ``request_host``;
    ``instance`` for updates (partial)."""

    name = serializers.CharField(max_length=R.MAX_NAME_LENGTH)
    description = serializers.CharField(max_length=R.MAX_DESCRIPTION_LENGTH, required=False, allow_blank=True)
    is_enabled = serializers.BooleanField(required=False)
    project_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, max_length=R.MAX_IDS
    )
    trigger = serializers.JSONField()
    conditions = serializers.JSONField(required=False)
    actions = serializers.JSONField(required=False)
    allow_automation_triggers = serializers.BooleanField(required=False)
    run_as = serializers.ChoiceField(choices=AutomationRule.RUN_AS_CHOICES, required=False)
    sort_order = serializers.FloatField(required=False)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate(self, attrs):
        instance = self.instance
        workspace = self.context["workspace"]
        project = self.context.get("project")

        if instance is not None and not {"project_ids", "trigger", "conditions", "actions"} & set(self.initial_data):
            # name / description / switches only: keep the stored documents as they are (a rule that references
            # a deleted state can still be renamed or disabled)
            attrs["project_ids"] = list(instance.project_ids or [])
            attrs["trigger"] = {"type": instance.trigger_type, "config": instance.trigger_config}
            attrs["conditions"] = instance.conditions
            attrs["actions"] = instance.actions
            return attrs

        # project_ids only make sense for workspace rules
        if project is not None:
            if attrs.get("project_ids"):
                raise serializers.ValidationError({"project_ids": ["Only workspace rules apply to other projects."]})
            project_ids = []
        else:
            if "project_ids" in attrs:
                project_ids = list(dict.fromkeys(str(pid) for pid in attrs["project_ids"]))
                if project_ids:
                    scope = Scope(workspace)
                    if set(project_ids) - scope.existing(R.KIND_PROJECTS, project_ids):
                        raise serializers.ValidationError({"project_ids": ["Unknown project."]})
            else:
                project_ids = list(instance.project_ids or []) if instance is not None else []
        attrs["project_ids"] = project_ids
        scope = Scope(workspace, project=project, project_ids=project_ids)

        # trigger, conditions and actions depend on each other and on the scope: always validate them together
        trigger = attrs.get("trigger")
        if trigger is None and instance is not None:
            trigger = {"type": instance.trigger_type, "config": instance.trigger_config}
        trigger = validate_trigger(trigger, scope)
        conditions = attrs.get("conditions", instance.conditions if instance is not None else None)
        actions = attrs.get("actions", instance.actions if instance is not None else None)
        attrs["trigger"] = trigger
        attrs["conditions"] = validate_conditions(conditions, scope, trigger["type"])
        attrs["actions"] = validate_actions(
            actions,
            scope,
            request_host=self.context.get("request_host"),
            previous_actions=instance.actions if instance is not None else None,
        )
        return attrs

    def apply(self, rule):
        """Copy the validated data onto ``rule`` (not saved)."""
        data = self.validated_data
        for key in ("name", "description", "is_enabled", "allow_automation_triggers", "run_as", "sort_order"):
            if key in data:
                setattr(rule, key, data[key])
        rule.project_ids = data["project_ids"]
        rule.trigger_type = data["trigger"]["type"]
        rule.trigger_config = data["trigger"]["config"]
        rule.conditions = data["conditions"]
        rule.actions = data["actions"]
        return rule


def _iso(value):
    return value.isoformat() if value else None


def _masked_actions(actions):
    masked = []
    for action in actions or []:
        config = dict(action.get("config") or {})
        if action.get("type") == R.A_SEND_WEBHOOK and config.get("secret"):
            config["secret"] = SECRET_MASK
        masked.append({**action, "config": config})
    return masked


def serialize_rule(rule, can_edit=False):
    """The rule as the contract describes it. ``send_webhook`` secrets are only shown to users who can edit."""
    return {
        "id": str(rule.id),
        "name": rule.name,
        "description": rule.description,
        "is_enabled": rule.is_enabled,
        "scope": rule.scope,
        "project": str(rule.project_id) if rule.project_id else None,
        "project_ids": [str(pid) for pid in (rule.project_ids or [])],
        "trigger": {"type": rule.trigger_type, "config": rule.trigger_config or {}},
        "conditions": rule.conditions or {"match": "all", "items": []},
        "actions": rule.actions if can_edit else _masked_actions(rule.actions),
        "allow_automation_triggers": rule.allow_automation_triggers,
        "run_as": rule.run_as,
        "sort_order": rule.sort_order,
        "created_by": str(rule.created_by_id) if rule.created_by_id else None,
        "created_at": _iso(rule.created_at),
        "updated_at": _iso(rule.updated_at),
        "last_run_at": _iso(rule.last_run_at),
        "last_run_status": rule.last_run_status,
        "run_count": rule.run_count,
        "next_run_at": _iso(rule.next_run_at),
    }


def serialize_run(run):
    issue = run.issue if run.issue_id and run.issue is not None and run.issue.deleted_at is None else None
    return {
        "id": str(run.id),
        "rule": str(run.rule_id),
        "rule_name": run.rule.name,
        "issue": {
            "id": str(issue.id),
            "key": f"{issue.project.identifier}-{issue.sequence_id}",
            "name": issue.name,
            "project_id": str(issue.project_id),
        }
        if issue is not None
        else None,
        "trigger_type": run.trigger_type,
        "status": run.status,
        "actions": run.actions or [],
        "error": run.error,
        "depth": run.depth,
        "duration_ms": run.duration_ms,
        "created_at": _iso(run.created_at),
        "event": {"summary": (run.event or {}).get("summary") or "", "url": (run.event or {}).get("url")},
    }
