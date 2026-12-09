/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type {
  IState,
  TAutomationAction,
  TAutomationActionType,
  TAutomationCatalog,
  TAutomationConditionField,
  TAutomationConditionOperator,
  TAutomationConditionValue,
  TAutomationConfigField,
  TAutomationRule,
  TAutomationRulePayload,
  TAutomationRunAs,
  TAutomationSchedule,
  TAutomationScope,
  TAutomationTrigger,
  TAutomationTriggerGroup,
  TAutomationTriggerType,
  TAutomationValueKind,
  TAutomationWorkItemField,
  TStateGroups,
} from "@plane/types";

export type TAutomationConfig = Record<string, unknown>;

export type TTranslate = (key: string, params?: Record<string, unknown>) => string;

export type TConditionDraft = {
  key: string;
  field: TAutomationConditionField | "";
  operator: TAutomationConditionOperator | "";
  value: TAutomationConditionValue | undefined;
};

export type TActionDraft = {
  key: string;
  type: TAutomationActionType | "";
  config: TAutomationConfig;
};

/** The rule editor's working copy: loose configs, so forms can be built from the catalog. */
export type TRuleDraft = {
  name: string;
  description: string;
  is_enabled: boolean;
  project_ids: string[];
  trigger: { type: TAutomationTriggerType | ""; config: TAutomationConfig };
  conditions: { match: "all" | "any"; items: TConditionDraft[] };
  actions: TActionDraft[];
  allow_automation_triggers: boolean;
  run_as: TAutomationRunAs;
};

export const TRIGGER_GROUP_ORDER: TAutomationTriggerGroup[] = ["work_item", "schedule", "manual", "github"];

export const STATE_GROUP_KEYS: TStateGroups[] = ["backlog", "unstarted", "started", "completed", "cancelled"];

export const WORK_ITEM_FIELDS: TAutomationWorkItemField[] = [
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
];

/** Used when the catalog does not list any. */
export const DEFAULT_SMART_VALUES = [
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
];

/** Kinds whose value is a set of ids / keys. */
const LIST_KINDS = new Set<TAutomationValueKind>([
  "states",
  "state_groups",
  "priorities",
  "users",
  "labels",
  "cycles",
  "modules",
  "projects",
  "github_repositories",
  "fields",
]);

/** Option-backed config keys that hold several values. */
const MULTI_OPTION_KEYS = new Set(["include", "recipients", "fields", "weekdays"]);

/** Whether a config field holds a list: `from_states`, `user_ids`, `label_ids`… but not `state_id` or `priority`. */
export const isMultiConfigField = (field: TAutomationConfigField): boolean => {
  // `fields` with options is a choice among them: `set_date.field` picks one, the update trigger's `fields` several
  if (field.kind === "fields" && field.options?.length) return MULTI_OPTION_KEYS.has(field.key);
  if (field.kind === "fields" || field.kind === "projects" || field.kind === "github_repositories") return true;
  if (field.key.endsWith("_ids")) return true;
  if (field.key.endsWith("_id")) return false;
  if (LIST_KINDS.has(field.kind)) return field.key.endsWith("s");
  if (field.options?.length) return MULTI_OPTION_KEYS.has(field.key);
  return false;
};

/** Condition values of list kinds are always sets ("state in [...]"). */
export const isListKind = (kind: TAutomationValueKind) => LIST_KINDS.has(kind);

export const newKey = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

export const DEFAULT_SCHEDULE: TAutomationSchedule = { frequency: "daily", time: "09:00", weekdays: [] };

/** Starting value of a config field. */
const defaultFieldValue = (field: TAutomationConfigField): unknown => {
  if (isMultiConfigField(field)) return [];
  if (field.options?.length && field.required) return field.options[0].value;
  switch (field.kind) {
    case "number":
      return field.key === "days_before" ? 1 : undefined;
    case "schedule":
      return { ...DEFAULT_SCHEDULE };
    case "none":
      // a flag; the webhook payload carries the work item unless switched off
      return field.key === "include_work_item";
    default:
      return undefined;
  }
};

/** The config a trigger / action starts with, from its catalog fields. */
export const buildDefaultConfig = (fields: TAutomationConfigField[] | undefined): TAutomationConfig => {
  const config: TAutomationConfig = {};
  (fields ?? []).forEach((field) => {
    if (field.kind === "date_mode") {
      config.mode = "clear";
      return;
    }
    const value = defaultFieldValue(field);
    if (value !== undefined) config[field.key] = value;
  });
  return config;
};

export const emptyDraft = (): TRuleDraft => ({
  name: "",
  description: "",
  is_enabled: true,
  project_ids: [],
  trigger: { type: "", config: {} },
  conditions: { match: "all", items: [] },
  actions: [],
  allow_automation_triggers: false,
  run_as: "automation",
});

export const ruleToDraft = (rule: TAutomationRule): TRuleDraft => ({
  name: rule.name,
  description: rule.description ?? "",
  is_enabled: rule.is_enabled,
  project_ids: rule.project_ids ?? [],
  trigger: { type: rule.trigger?.type ?? "", config: { ...((rule.trigger?.config ?? {}) as TAutomationConfig) } },
  conditions: {
    match: rule.conditions?.match ?? "all",
    items: (rule.conditions?.items ?? []).map((item) => ({
      key: newKey(),
      field: item.field,
      operator: item.operator,
      value: item.value,
    })),
  },
  actions: (rule.actions ?? []).map((item) => ({
    key: newKey(),
    type: item.type,
    config: { ...(item.config as TAutomationConfig) },
  })),
  allow_automation_triggers: rule.allow_automation_triggers ?? false,
  run_as: rule.run_as ?? "automation",
});

/** Drops keys left undefined by the forms. */
const cleanConfig = (config: TAutomationConfig): TAutomationConfig =>
  Object.fromEntries(Object.entries(config).filter(([, value]) => value !== undefined));

export const draftToPayload = (
  draft: TRuleDraft,
  scope: TAutomationScope,
  catalog: TAutomationCatalog | undefined
): TAutomationRulePayload => ({
  name: draft.name.trim(),
  description: draft.description.trim(),
  is_enabled: draft.is_enabled,
  project_ids: scope === "workspace" ? draft.project_ids : [],
  trigger: { type: draft.trigger.type, config: cleanConfig(draft.trigger.config) } as TAutomationTrigger,
  conditions: {
    match: draft.conditions.match,
    items: draft.conditions.items
      .filter((item) => item.field && item.operator)
      .map((item) => {
        const kind = getOperatorKind(catalog, item.field, item.operator);
        const field = item.field as TAutomationConditionField;
        const operator = item.operator as TAutomationConditionOperator;
        return kind === "none" ? { field, operator } : { field, operator, value: item.value ?? null };
      }),
  },
  actions: draft.actions
    .filter((item) => item.type)
    .map((item) => ({ type: item.type, config: cleanConfig(item.config) }) as TAutomationAction),
  allow_automation_triggers: draft.allow_automation_triggers,
  run_as: draft.run_as,
});

export const getOperatorKind = (
  catalog: TAutomationCatalog | undefined,
  field: TAutomationConditionField | "",
  operator: TAutomationConditionOperator | ""
): TAutomationValueKind | undefined =>
  catalog?.conditions.find((item) => item.field === field)?.operators.find((item) => item.operator === operator)?.value;

const isGitHubTrigger = (type: string) => type.startsWith("github_");
const isPullRequestTrigger = (type: string) => type.startsWith("github_pull_request_");

/** Conditions that make sense for the trigger: GitHub fields only for GitHub triggers. */
export const isConditionFieldAvailable = (field: TAutomationConditionField, triggerType: string) => {
  if (field === "github_repository") return isGitHubTrigger(triggerType);
  if (field === "github_base_branch") return isPullRequestTrigger(triggerType);
  return true;
};

const isFilled = (value: unknown): boolean => {
  if (value === undefined || value === null) return false;
  if (typeof value === "string") return value.trim().length > 0;
  if (typeof value === "number") return Number.isFinite(value);
  if (Array.isArray(value)) return value.length > 0;
  return true;
};

/** Whether a required config field has a usable value. */
export const isConfigFieldFilled = (field: TAutomationConfigField, config: TAutomationConfig): boolean => {
  if (field.kind === "date_mode") {
    const mode = config.mode;
    if (mode === "absolute") return isFilled(config.date);
    if (mode === "relative") return isFilled(config.days);
    return mode === "clear";
  }
  if (field.kind === "schedule") {
    const schedule = config[field.key] as TAutomationSchedule | undefined;
    if (!schedule?.frequency) return false;
    if (schedule.frequency === "weekly") return (schedule.weekdays ?? []).length > 0;
    return true;
  }
  // a workspace rule may target a state group instead of a state
  if (field.key === "state_id" && isFilled(config.state_group)) return true;
  if (field.key === "state_group" && isFilled(config.state_id)) return true;
  if (field.kind === "none") return true;
  return isFilled(config[field.key]);
};

/** Client-side validation; keys are the same paths the server errors use ("name", "actions.0", …). */
export const validateDraft = (draft: TRuleDraft, catalog: TAutomationCatalog | undefined, t: TTranslate) => {
  const errors: Record<string, string> = {};
  if (!draft.name.trim()) errors.name = t("automation_rules.validation.name_required");
  if (!draft.trigger.type) errors.trigger = t("automation_rules.validation.trigger_required");
  else {
    const triggerFields = catalog?.triggers.find((item) => item.type === draft.trigger.type)?.config_fields ?? [];
    const missing = triggerFields.find((field) => field.required && !isConfigFieldFilled(field, draft.trigger.config));
    if (missing) errors.trigger = t("automation_rules.validation.fill_required");
  }
  draft.conditions.items.forEach((item, index) => {
    if (!item.field || !item.operator) {
      errors[`conditions.items.${index}`] = t("automation_rules.validation.condition_incomplete");
      return;
    }
    const kind = getOperatorKind(catalog, item.field, item.operator);
    if (kind && kind !== "none" && !isFilled(item.value))
      errors[`conditions.items.${index}`] = t("automation_rules.validation.condition_value_required");
  });
  if (draft.actions.length === 0) errors.actions = t("automation_rules.validation.action_required");
  draft.actions.forEach((item, index) => {
    if (!item.type) {
      errors[`actions.${index}`] = t("automation_rules.validation.action_type_required");
      return;
    }
    const fields = catalog?.actions.find((action) => action.type === item.type)?.config_fields ?? [];
    const missing = fields.find((field) => field.required && !isConfigFieldFilled(field, item.config));
    if (missing) errors[`actions.${index}`] = t("automation_rules.validation.fill_required");
  });
  return errors;
};

/**
 * DRF validation errors ({ "name": ["…"], "actions": [{ "config": { "state_id": ["…"] } }] }) as
 * ["actions.0.config.state_id", "…"] pairs.
 */
export const flattenServerErrors = (error: unknown, path: string[] = []): [string, string][] => {
  if (error === null || error === undefined) return [];
  if (typeof error === "string") return [[path.join("."), error]];
  if (Array.isArray(error)) {
    if (error.every((item) => typeof item === "string")) return error.map((item) => [path.join("."), item as string]);
    return error.flatMap((item, index) => flattenServerErrors(item, [...path, String(index)]));
  }
  if (typeof error === "object")
    return Object.entries(error as Record<string, unknown>).flatMap(([key, value]) =>
      flattenServerErrors(value, [...path, key])
    );
  return [];
};

/** Server messages grouped by the editor section they belong to ("name", "trigger", "actions.1", …). */
export const groupServerErrors = (error: unknown): Record<string, string> => {
  const grouped: Record<string, string> = {};
  flattenServerErrors(error).forEach(([path, message]) => {
    const parts = path.split(".");
    let key = parts[0] || "non_field_errors";
    if (parts[0] === "actions" && parts[1] !== undefined && /^\d+$/.test(parts[1])) key = `actions.${parts[1]}`;
    if (parts[0] === "conditions" && parts[1] === "items" && parts[2] !== undefined)
      key = `conditions.items.${parts[2]}`;
    if (["detail", "error", "non_field_errors"].includes(parts[0])) key = "non_field_errors";
    const label = parts.length > 1 ? parts[parts.length - 1] : "";
    const text = label && !/^\d+$/.test(label) && key !== parts.join(".") ? `${label}: ${message}` : message;
    grouped[key] = grouped[key] ? `${grouped[key]} ${text}` : text;
  });
  return grouped;
};

/** "Work item created", "Pull request merged"… */
export const triggerLabel = (t: TTranslate, type: string) => t(`automation_rules.triggers.${type}`);

/** t(key) when the key exists, otherwise `fallback`. */
export const translateOr = (t: TTranslate, key: string, fallback: string) => {
  const value = t(key);
  return value === key ? fallback : value;
};

const humanize = (key: string) => {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

export const configFieldLabel = (t: TTranslate, key: string) =>
  translateOr(t, `automation_rules.config_fields.${key}`, humanize(key));

export const optionLabel = (t: TTranslate, value: string, fallback: string) =>
  translateOr(t, `automation_rules.option_values.${value}`, fallback || humanize(value));

/** Short weekday names, Monday first (index 0 = Monday, as the scheduler counts). */
export const weekdayNames = (locale: string, style: "short" | "long" = "short") => {
  // 2024-01-01 was a Monday
  const formatter = new Intl.DateTimeFormat(locale || "en", { weekday: style, timeZone: "UTC" });
  return Array.from({ length: 7 }, (_, index) => formatter.format(new Date(Date.UTC(2024, 0, 1 + index))));
};

/** One line describing when the rule fires, e.g. "When: Work item created" or "Every Monday at 09:00". */
export const triggerSummary = (t: TTranslate, rule: Pick<TAutomationRule, "trigger">, locale: string) => {
  const type = rule.trigger?.type;
  if (!type) return "";
  const config = (rule.trigger.config ?? {}) as TAutomationConfig;
  if (type === "scheduled") {
    const schedule = config.schedule as TAutomationSchedule | undefined;
    if (schedule?.frequency === "hourly") return t("automation_rules.schedule.summary_hourly");
    if (schedule?.frequency === "weekly") {
      const names = weekdayNames(locale);
      const days = (schedule.weekdays ?? []).map((day) => names[day]).filter(Boolean);
      return t("automation_rules.schedule.summary_weekly", { days: days.join(", "), time: schedule.time ?? "" });
    }
    return t("automation_rules.schedule.summary_daily", { time: schedule?.time ?? "" });
  }
  if (type === "due_date_approaching")
    return t("automation_rules.list.due_summary", { count: Number(config.days_before ?? 1) });
  return t("automation_rules.list.when", { trigger: triggerLabel(t, type) });
};

/** Prefill of a rule template; `null` when the project lacks what the template needs. */
export type TRuleTemplateKey =
  | "pr_merged_done"
  | "pr_opened_in_progress"
  | "sub_items_done_parent_done"
  | "assign_creator"
  | "due_tomorrow_notify"
  | "comment_on_reopen";

export const RULE_TEMPLATE_KEYS: TRuleTemplateKey[] = [
  "pr_merged_done",
  "pr_opened_in_progress",
  "sub_items_done_parent_done",
  "assign_creator",
  "due_tomorrow_notify",
  "comment_on_reopen",
];

/**
 * Builds the draft a template pre-fills. Project rules target the project's first state of a group;
 * workspace rules (no single project) target the group itself (`state_group`).
 */
export const buildTemplateDraft = (key: TRuleTemplateKey, states: IState[] | undefined, t: TTranslate): TRuleDraft => {
  const draft = emptyDraft();
  const stateTarget = (group: TStateGroups): TAutomationConfig => {
    const state = (states ?? []).find((item) => item.group === group);
    return state ? { state_id: state.id } : { state_group: group };
  };
  const action = (type: TAutomationActionType, config: TAutomationConfig): TActionDraft => ({
    key: newKey(),
    type,
    config,
  });
  draft.name = t(`automation_rules.templates.${key}.title`);
  draft.description = t(`automation_rules.templates.${key}.description`);
  switch (key) {
    case "pr_merged_done":
      draft.trigger = { type: "github_pull_request_merged", config: { repositories: [] } };
      draft.actions = [action("set_state", stateTarget("completed"))];
      break;
    case "pr_opened_in_progress":
      draft.trigger = { type: "github_pull_request_opened", config: { repositories: [] } };
      draft.actions = [action("set_state", stateTarget("started"))];
      break;
    case "sub_items_done_parent_done":
      // fires on the parent, so the parent's own state is the one that changes
      draft.trigger = { type: "sub_work_items_completed", config: {} };
      draft.actions = [action("set_state", stateTarget("completed"))];
      break;
    case "assign_creator":
      draft.trigger = { type: "work_item_created", config: {} };
      draft.actions = [action("assign", { mode: "add", user_ids: [], include: ["creator"] })];
      break;
    case "due_tomorrow_notify":
      draft.trigger = { type: "due_date_approaching", config: { days_before: 1 } };
      draft.actions = [
        action("notify", {
          recipients: ["assignees"],
          user_ids: [],
          message: t("automation_rules.templates.due_tomorrow_notify.message"),
        }),
      ];
      break;
    case "comment_on_reopen":
      draft.trigger = {
        type: "state_changed",
        config: { from_states: [], from_groups: ["completed"], to_states: [], to_groups: ["started", "unstarted"] },
      };
      draft.actions = [action("add_comment", { body: t("automation_rules.templates.comment_on_reopen.comment") })];
      break;
  }
  return draft;
};

export const isTemplateKey = (value: string | null | undefined): value is TRuleTemplateKey =>
  !!value && (RULE_TEMPLATE_KEYS as string[]).includes(value);
