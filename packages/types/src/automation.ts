/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// local imports
import type { TIssuePriorities } from "./issues";
import type { TStateGroups } from "./state";

/** Where a rule lives: a project, or the workspace (optionally limited to some projects). */
export type TAutomationScope = "project" | "workspace";

/** Outcome of one rule execution. */
export type TAutomationRunStatus = "success" | "no_match" | "skipped" | "error" | "partial";

/** Outcome of one action inside a run. */
export type TAutomationActionStatus = "success" | "skipped" | "error";

/** Actor of the changes a rule makes: the workspace "Automation" bot user, or the rule's creator. */
export type TAutomationRunAs = "automation" | "owner";

/** How the editor groups the trigger picker. */
export type TAutomationTriggerGroup = "work_item" | "schedule" | "manual" | "github";

export type TAutomationGitHubTriggerType =
  | "github_branch_created"
  | "github_commit_pushed"
  | "github_pull_request_opened"
  | "github_pull_request_draft"
  | "github_pull_request_ready_for_review"
  | "github_pull_request_merged"
  | "github_pull_request_closed"
  | "github_pull_request_reopened";

export type TAutomationTriggerType =
  | "work_item_created"
  | "work_item_updated"
  | "state_changed"
  | "comment_created"
  | "sub_work_items_completed"
  | "due_date_approaching"
  | "scheduled"
  | "manual"
  | TAutomationGitHubTriggerType;

export type TAutomationActionType =
  | "set_state"
  | "set_priority"
  | "assign"
  | "unassign"
  | "add_labels"
  | "remove_labels"
  | "set_date"
  | "add_to_cycle"
  | "add_to_module"
  | "add_comment"
  | "create_sub_work_item"
  | "set_parent_state"
  | "notify"
  | "send_webhook";

export type TAutomationConditionField =
  | "state"
  | "state_group"
  | "priority"
  | "assignees"
  | "labels"
  | "cycle"
  | "module"
  | "parent"
  | "start_date"
  | "target_date"
  | "created_by"
  | "title"
  | "actor"
  | "github_repository"
  | "github_base_branch";

export type TAutomationConditionOperator =
  | "in"
  | "not_in"
  | "contains_any"
  | "contains_all"
  | "contains_none"
  | "is_empty"
  | "is_not_empty"
  | "overdue"
  | "before_today"
  | "after_today"
  | "within_next_days"
  | "contains"
  | "not_contains"
  | "is_automation"
  | "is_not_automation"
  | "equals";

/** What kind of value a config field or a condition operator takes; the editor builds its inputs from it. */
export type TAutomationValueKind =
  | "states"
  | "state_groups"
  | "priorities"
  | "users"
  | "labels"
  | "cycles"
  | "modules"
  | "projects"
  | "github_repositories"
  | "fields"
  | "number"
  | "text"
  | "template"
  | "url"
  | "schedule"
  | "date_mode"
  | "none";

/** Work item fields `work_item_updated` can watch. */
export type TAutomationWorkItemField =
  | "state"
  | "priority"
  | "assignees"
  | "labels"
  | "start_date"
  | "target_date"
  | "cycle"
  | "module"
  | "parent"
  | "estimate"
  | "name"
  | "description";

export type TAutomationScheduleFrequency = "hourly" | "daily" | "weekly";

export type TAutomationSchedule = {
  frequency: TAutomationScheduleFrequency;
  /** "HH:MM", workspace timezone */
  time: string;
  /** 0 = Monday … 6 = Sunday; weekly only */
  weekdays: number[];
};

// ---------------------------------------------------------------------------------------------------------------------
// Trigger
// ---------------------------------------------------------------------------------------------------------------------

type TEmptyConfig = Record<string, never>;

export type TAutomationGitHubTriggerConfig = {
  /** "owner/repo"; empty = any repository */
  repositories?: string[];
};

export type TAutomationTriggerConfigMap = {
  work_item_created: TEmptyConfig;
  /** empty `fields` = any of the watched fields */
  work_item_updated: { fields?: TAutomationWorkItemField[] };
  /** each list empty = any */
  state_changed: {
    from_states?: string[];
    from_groups?: TStateGroups[];
    to_states?: string[];
    to_groups?: TStateGroups[];
  };
  comment_created: TEmptyConfig;
  /** fires on the parent when its last open child is completed or cancelled */
  sub_work_items_completed: TEmptyConfig;
  due_date_approaching: { days_before: number };
  scheduled: { schedule: TAutomationSchedule };
  manual: TEmptyConfig;
} & Record<TAutomationGitHubTriggerType, TAutomationGitHubTriggerConfig>;

export type TAutomationTrigger = {
  [K in TAutomationTriggerType]: { type: K; config: TAutomationTriggerConfigMap[K] };
}[TAutomationTriggerType];

// ---------------------------------------------------------------------------------------------------------------------
// Conditions
// ---------------------------------------------------------------------------------------------------------------------

/** `value` depends on the operator's value kind: a list of ids / keys, a number, a string, or nothing. */
export type TAutomationConditionValue = string[] | string | number | null;

export type TAutomationCondition = {
  field: TAutomationConditionField;
  operator: TAutomationConditionOperator;
  value?: TAutomationConditionValue;
};

export type TAutomationConditions = {
  match: "all" | "any";
  items: TAutomationCondition[];
};

// ---------------------------------------------------------------------------------------------------------------------
// Actions
// ---------------------------------------------------------------------------------------------------------------------

export type TAutomationDateMode = "clear" | "absolute" | "relative";

export type TAutomationNotifyRecipient = "assignees" | "creator" | "subscribers";

export type TAutomationActionConfigMap = {
  /** project rules: `state_id`; workspace rules may use `state_group` (first state of that group in the item's project) */
  set_state: { state_id?: string; state_group?: TStateGroups };
  set_priority: { priority: TIssuePriorities };
  assign: { mode: "add" | "set"; user_ids: string[]; include?: ("creator" | "actor")[] };
  unassign: { user_ids: string[]; all?: boolean };
  add_labels: { label_ids: string[] };
  remove_labels: { label_ids: string[] };
  set_date: {
    field: "start_date" | "target_date";
    mode: TAutomationDateMode;
    /** "YYYY-MM-DD", absolute mode */
    date?: string;
    /** days from the run date, relative mode */
    days?: number;
  };
  /** a cycle id, or "active" for the project's active cycle */
  add_to_cycle: { cycle_id: string };
  add_to_module: { module_ids: string[] };
  /** template: smart values allowed */
  add_comment: { body: string };
  create_sub_work_item: {
    title: string;
    state_id?: string;
    priority?: TIssuePriorities;
    assignee_ids?: string[];
  };
  set_parent_state: { state_id?: string; state_group?: TStateGroups };
  notify: { recipients: TAutomationNotifyRecipient[]; user_ids: string[]; message: string };
  send_webhook: { url: string; secret?: string; include_work_item?: boolean };
};

export type TAutomationAction = {
  [K in TAutomationActionType]: { type: K; config: TAutomationActionConfigMap[K] };
}[TAutomationActionType];

// ---------------------------------------------------------------------------------------------------------------------
// Rule
// ---------------------------------------------------------------------------------------------------------------------

export type TAutomationRule = {
  id: string;
  name: string;
  description: string;
  is_enabled: boolean;
  scope: TAutomationScope;
  /** set for project rules */
  project: string | null;
  /** workspace rules: projects the rule applies to; [] = all projects */
  project_ids: string[];
  trigger: TAutomationTrigger;
  conditions: TAutomationConditions;
  actions: TAutomationAction[];
  /** whether events caused by automations may fire this rule */
  allow_automation_triggers: boolean;
  run_as: TAutomationRunAs;
  sort_order: number;
  created_by: string;
  created_at: string;
  updated_at: string;
  last_run_at: string | null;
  last_run_status: TAutomationRunStatus | null;
  run_count: number;
};

/** Writable fields of a rule. */
export type TAutomationRulePayload = Pick<
  TAutomationRule,
  | "name"
  | "description"
  | "is_enabled"
  | "project_ids"
  | "trigger"
  | "conditions"
  | "actions"
  | "allow_automation_triggers"
  | "run_as"
>;

export type TAutomationRulesResponse = {
  results: TAutomationRule[];
};

// ---------------------------------------------------------------------------------------------------------------------
// Runs
// ---------------------------------------------------------------------------------------------------------------------

export type TAutomationRunActionResult = {
  type: TAutomationActionType;
  status: TAutomationActionStatus;
  message: string;
};

export type TAutomationRun = {
  id: string;
  rule: string;
  rule_name: string;
  issue: { id: string; key: string; name: string; project_id: string } | null;
  trigger_type: TAutomationTriggerType;
  status: TAutomationRunStatus;
  actions: TAutomationRunActionResult[];
  error: string | null;
  /** how many automations deep this run was triggered (0 = by a person / an outside event) */
  depth: number;
  duration_ms: number;
  created_at: string;
  event: { summary: string; url: string | null } | null;
};

/** Plane cursor pagination of runs. */
export type TAutomationRunsResponse = {
  results: TAutomationRun[];
  next_cursor?: string;
  prev_cursor?: string;
  next_page_results?: boolean;
  prev_page_results?: boolean;
  count?: number;
  total_pages?: number;
  total_results?: number;
};

export type TAutomationRunsQuery = {
  /** only the runs of this rule */
  ruleId?: string;
  status?: TAutomationRunStatus;
  cursor?: string;
  perPage?: number;
};

// ---------------------------------------------------------------------------------------------------------------------
// Catalog: what the editor can build
// ---------------------------------------------------------------------------------------------------------------------

export type TAutomationFieldOption = { value: string; label: string };

export type TAutomationConfigField = {
  key: string;
  kind: TAutomationValueKind;
  required: boolean;
  options?: TAutomationFieldOption[];
};

export type TAutomationCatalogTrigger = {
  type: TAutomationTriggerType;
  group: TAutomationTriggerGroup;
  config_fields: TAutomationConfigField[];
};

export type TAutomationCatalogOperator = {
  operator: TAutomationConditionOperator;
  value: TAutomationValueKind;
};

export type TAutomationCatalogCondition = {
  field: TAutomationConditionField;
  operators: TAutomationCatalogOperator[];
};

export type TAutomationCatalogAction = {
  type: TAutomationActionType;
  config_fields: TAutomationConfigField[];
};

export type TAutomationCatalog = {
  triggers: TAutomationCatalogTrigger[];
  conditions: TAutomationCatalogCondition[];
  actions: TAutomationCatalogAction[];
  /** e.g. "work_item.key"; used in templates as {{work_item.key}} */
  smart_values: string[];
};

// ---------------------------------------------------------------------------------------------------------------------
// Manual runs on a work item
// ---------------------------------------------------------------------------------------------------------------------

export type TAutomationManualRule = {
  id: string;
  name: string;
  scope: TAutomationScope;
};

export type TAutomationManualRulesResponse = {
  results: TAutomationManualRule[];
};

export type TAutomationManualRunResponse = {
  run_id: string;
};
