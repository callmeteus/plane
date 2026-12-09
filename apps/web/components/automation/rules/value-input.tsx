/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
// plane imports
import { Checkbox } from "@makeplane/propel/components/checkbox";
import { Input } from "@makeplane/propel/components/input";
import { Switch } from "@makeplane/propel/components/switch";
import { EIconSize, ISSUE_PRIORITIES } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { PriorityIcon, StateGroupIcon } from "@plane/blocks/icons";
import type {
  ICycle,
  TAutomationDateMode,
  TAutomationFieldOption,
  TAutomationSchedule,
  TAutomationScheduleFrequency,
  TAutomationValueKind,
  TIssuePriorities,
} from "@plane/types";
import { cn } from "@plane/utils";
// components
import { CycleSelect } from "@/components/dropdowns/cycle/cycle-select";
import { LabelSelect } from "@/components/dropdowns/label/label-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { ModuleSelect } from "@/components/dropdowns/module/module-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { ProjectSelect } from "@/components/dropdowns/project/project-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
// hooks
import { useCycle } from "@/hooks/store/use-cycle";
import { useProjectState } from "@/hooks/store/use-project-state";
// local imports
import { useAutomationEditor } from "./editor-context";
import { DEFAULT_SCHEDULE, STATE_GROUP_KEYS, WORK_ITEM_FIELDS, optionLabel, weekdayNames } from "./helpers";
import type { TAutomationOption } from "./option-select";
import { AutomationOptionSelect } from "./option-select";
import { AutomationTemplateInput } from "./template-input";

export type TAutomationValueInputProps = {
  kind: TAutomationValueKind;
  /** Config key ("state_id", "from_groups"…) or condition field; picks wording and special cases. */
  fieldKey: string;
  multiple: boolean;
  value: unknown;
  onChange: (value: unknown) => void;
  /** Catalog options of the field, when it has a fixed list. */
  options?: TAutomationFieldOption[];
  placeholder?: string;
  /** For `date_mode`, which edits several keys of the config at once. */
  config?: Record<string, unknown>;
  onConfigChange?: (changes: Record<string, unknown>) => void;
  /** Label of a flag (`none` kind config field). */
  label?: string;
  /** The config accepts `state_group` instead of `state_id` (set state actions of workspace rules). */
  allowStateGroup?: boolean;
};

/** Kinds whose catalog `options` replace the input with a fixed list (pickers of ids keep their own UI). */
const OPTION_KINDS = new Set<TAutomationValueKind>(["text", "none", "number", "url", "template"]);

const asArray = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

const asString = (value: unknown): string => (typeof value === "string" ? value : "");

/** Shown where a project-specific picker has no single project to read from. */
function NeedsProjectHint() {
  const { t } = useTranslation();
  return (
    <p className="rounded-md border border-dashed border-subtle px-3 py-2 text-caption-md-regular text-tertiary">
      {t("automation_rules.editor.needs_single_project")}
    </p>
  );
}

const ProjectStatesSelect = observer(function ProjectStatesSelect(props: {
  projectId: string;
  value: string[];
  onChange: (value: string[]) => void;
}) {
  const { projectId, value, onChange } = props;
  const { t } = useTranslation();
  const { workspaceSlug, disabled } = useAutomationEditor();
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const states = getProjectStates(projectId);

  useEffect(() => {
    if (!states && workspaceSlug) void fetchProjectStates(workspaceSlug, projectId).catch(() => undefined);
  }, [states, workspaceSlug, projectId, fetchProjectStates]);

  const options: TAutomationOption[] = (states ?? []).map((state) => ({
    id: state.id,
    label: state.name,
    icon: <StateGroupIcon stateGroup={state.group} color={state.color} size={EIconSize.LG} />,
  }));
  return (
    <AutomationOptionSelect
      multiple
      options={options}
      value={value}
      onChange={onChange}
      disabled={disabled}
      placeholder={t("automation_rules.editor.any_state")}
    />
  );
});

const ProjectCyclesSelect = observer(function ProjectCyclesSelect(props: {
  projectId: string;
  value: string[];
  onChange: (value: string[]) => void;
}) {
  const { projectId, value, onChange } = props;
  const { t } = useTranslation();
  const { workspaceSlug, disabled } = useAutomationEditor();
  const { getProjectCycleDetails, fetchAllCycles } = useCycle();
  const cycles = getProjectCycleDetails(projectId);

  useEffect(() => {
    if (!cycles && workspaceSlug) void fetchAllCycles(workspaceSlug, projectId).catch(() => undefined);
  }, [cycles, workspaceSlug, projectId, fetchAllCycles]);

  const options: TAutomationOption[] = (cycles ?? []).map((cycle: ICycle) => ({ id: cycle.id, label: cycle.name }));
  return (
    <AutomationOptionSelect
      multiple
      options={options}
      value={value}
      onChange={onChange}
      disabled={disabled}
      placeholder={t("automation_rules.editor.choose_cycles")}
    />
  );
});

/** Single cycle, or the project's active cycle ("active"). */
function CycleOrActiveInput(props: {
  projectId: string | undefined;
  value: string;
  onChange: (value: string) => void;
}) {
  const { projectId, value, onChange } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const isActive = value === "active";
  return (
    <div className="flex flex-col gap-2">
      <Checkbox
        label={t("automation_rules.editor.active_cycle")}
        checked={isActive}
        disabled={disabled}
        onCheckedChange={(checked) => onChange(checked ? "active" : "")}
      />
      {!isActive &&
        (projectId ? (
          <CycleSelect
            projectId={projectId}
            value={value || null}
            onChange={(cycleId) => onChange(cycleId ?? "")}
            variant="select-lg"
            disabled={disabled}
            placeholder={t("automation_rules.editor.choose_cycle")}
          />
        ) : (
          <NeedsProjectHint />
        ))}
    </div>
  );
}

function ScheduleInput(props: { value: unknown; onChange: (value: TAutomationSchedule) => void }) {
  const { t, currentLocale } = useTranslation();
  const { disabled } = useAutomationEditor();
  const schedule: TAutomationSchedule = { ...DEFAULT_SCHEDULE, ...(props.value as Partial<TAutomationSchedule>) };
  const update = (changes: Partial<TAutomationSchedule>) => props.onChange({ ...schedule, ...changes });
  const frequencies: TAutomationScheduleFrequency[] = ["hourly", "daily", "weekly"];
  const names = weekdayNames(currentLocale);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <AutomationOptionSelect
          className="sm:w-48"
          options={frequencies.map((frequency) => ({
            id: frequency,
            label: t(`automation_rules.schedule.${frequency}`),
          }))}
          value={schedule.frequency}
          onChange={(frequency) => update({ frequency: frequency as TAutomationScheduleFrequency })}
          disabled={disabled}
          placeholder={t("automation_rules.schedule.frequency")}
        />
        {schedule.frequency !== "hourly" && (
          <div className="flex items-center gap-2">
            <span className="text-body-xs-regular text-secondary">{t("automation_rules.schedule.at")}</span>
            <Input
              size="lg"
              type="time"
              value={schedule.time}
              disabled={disabled}
              aria-label={t("automation_rules.schedule.time")}
              onChange={(event) => update({ time: event.target.value })}
            />
          </div>
        )}
      </div>
      {schedule.frequency === "weekly" && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={t("automation_rules.schedule.weekdays")}>
          {names.map((name, index) => {
            const isSelected = schedule.weekdays.includes(index);
            return (
              <button
                key={name}
                type="button"
                disabled={disabled}
                aria-pressed={isSelected}
                onClick={() =>
                  update({
                    weekdays: isSelected
                      ? schedule.weekdays.filter((day) => day !== index)
                      : names.map((_, day) => day).filter((day) => day === index || schedule.weekdays.includes(day)),
                  })
                }
                className={cn(
                  "rounded-md border px-2.5 py-1 text-caption-md-medium transition-colors",
                  isSelected
                    ? "border-accent-strong bg-accent-subtle text-accent-primary"
                    : "border-subtle text-secondary hover:bg-layer-1"
                )}
              >
                {name}
              </button>
            );
          })}
        </div>
      )}
      <p className="text-caption-md-regular text-tertiary">{t("automation_rules.schedule.timezone_hint")}</p>
    </div>
  );
}

function DateModeInput(props: {
  config: Record<string, unknown>;
  onConfigChange: (changes: Record<string, unknown>) => void;
}) {
  const { config, onConfigChange } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const mode = (asString(config.mode) || "clear") as TAutomationDateMode;
  const modes: TAutomationDateMode[] = ["clear", "absolute", "relative"];
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
      <AutomationOptionSelect
        className="sm:w-56"
        options={modes.map((item) => ({ id: item, label: t(`automation_rules.date_mode.${item}`) }))}
        value={mode}
        onChange={(next) => onConfigChange({ mode: next, date: undefined, days: undefined })}
        disabled={disabled}
        placeholder={t("automation_rules.date_mode.label")}
      />
      {mode === "absolute" && (
        <Input
          size="lg"
          type="date"
          value={asString(config.date)}
          disabled={disabled}
          aria-label={t("automation_rules.date_mode.date")}
          onChange={(event) => onConfigChange({ date: event.target.value || undefined })}
        />
      )}
      {mode === "relative" && (
        <div className="flex items-center gap-2">
          <div className="w-24">
            <Input
              size="lg"
              type="number"
              value={typeof config.days === "number" ? String(config.days) : ""}
              disabled={disabled}
              aria-label={t("automation_rules.date_mode.days")}
              onChange={(event) =>
                onConfigChange({ days: event.target.value === "" ? undefined : Number(event.target.value) })
              }
            />
          </div>
          <span className="text-body-xs-regular text-secondary">{t("automation_rules.date_mode.days_from_run")}</span>
        </div>
      )}
    </div>
  );
}

/**
 * One value of a trigger / action config field or of a condition, rendered from its value kind.
 * Project-specific pickers read the editor's `pickerProjectId`; without one they explain why they
 * are unavailable (states fall back to state groups where the contract allows it).
 */
export const AutomationValueInput = observer(function AutomationValueInput(props: TAutomationValueInputProps) {
  const {
    kind,
    fieldKey,
    multiple,
    value,
    onChange,
    options,
    placeholder,
    config,
    onConfigChange,
    label,
    allowStateGroup = false,
  } = props;
  const { t } = useTranslation();
  const { scope, pickerProjectId, disabled, repositories } = useAutomationEditor();
  const list = asArray(value);

  // a fixed option list from the catalog wins over the kind's own picker
  if (options?.length && OPTION_KINDS.has(kind)) {
    const fieldOptions: TAutomationOption[] = options.map((option) => ({
      id: option.value,
      label: optionLabel(t, option.value, option.label),
    }));
    return multiple ? (
      <AutomationOptionSelect
        multiple
        options={fieldOptions}
        value={list}
        onChange={onChange}
        disabled={disabled}
        placeholder={placeholder ?? t("automation_rules.editor.choose")}
      />
    ) : (
      <AutomationOptionSelect
        options={fieldOptions}
        value={asString(value) || null}
        onChange={onChange}
        disabled={disabled}
        placeholder={placeholder ?? t("automation_rules.editor.choose")}
      />
    );
  }

  switch (kind) {
    case "states": {
      if (!pickerProjectId) {
        // workspace rules spanning projects: a single target state becomes "first state of a group"
        if (!multiple && onConfigChange && allowStateGroup && fieldKey === "state_id")
          return (
            <div className="flex flex-col gap-1.5">
              <AutomationOptionSelect
                options={STATE_GROUP_KEYS.map((group) => ({
                  id: group,
                  label: t(`workspace_projects.state.${group}`),
                  icon: <StateGroupIcon stateGroup={group} size={EIconSize.LG} />,
                }))}
                value={asString(config?.state_group) || null}
                onChange={(group) => onConfigChange({ state_group: group, [fieldKey]: undefined })}
                disabled={disabled}
                placeholder={t("automation_rules.editor.choose_state_group")}
              />
              <p className="text-caption-md-regular text-tertiary">
                {t("automation_rules.editor.state_group_fallback")}
              </p>
            </div>
          );
        return <NeedsProjectHint />;
      }
      if (multiple) return <ProjectStatesSelect projectId={pickerProjectId} value={list} onChange={onChange} />;
      return (
        <StateSelect
          projectId={pickerProjectId}
          value={asString(value) || null}
          onChange={(stateId) =>
            onConfigChange ? onConfigChange({ [fieldKey]: stateId, state_group: undefined }) : onChange(stateId)
          }
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_state")}
        />
      );
    }
    case "state_groups": {
      const groupOptions: TAutomationOption[] = STATE_GROUP_KEYS.map((group) => ({
        id: group,
        label: t(`workspace_projects.state.${group}`),
        icon: <StateGroupIcon stateGroup={group} size={EIconSize.LG} />,
      }));
      return multiple ? (
        <AutomationOptionSelect
          multiple
          options={groupOptions}
          value={list}
          onChange={onChange}
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.any_state_group")}
        />
      ) : (
        <AutomationOptionSelect
          options={groupOptions}
          value={asString(value) || null}
          onChange={(group) =>
            onConfigChange && fieldKey === "state_group"
              ? onConfigChange({ state_group: group, state_id: undefined })
              : onChange(group)
          }
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_state_group")}
        />
      );
    }
    case "priorities": {
      if (!multiple)
        return (
          <PrioritySelect
            value={(asString(value) || null) as TIssuePriorities | null}
            onChange={onChange}
            variant="select-lg"
            disabled={disabled}
            placeholder={placeholder}
          />
        );
      const priorityOptions: TAutomationOption[] = ISSUE_PRIORITIES.map((priority) => ({
        id: priority.key,
        label: priority.key === "none" ? t("common.none") : t(`issue.priority.${priority.key}`),
        icon: <PriorityIcon priority={priority.key} />,
      }));
      return (
        <AutomationOptionSelect
          multiple
          options={priorityOptions}
          value={list}
          onChange={onChange}
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_priorities")}
        />
      );
    }
    case "users": {
      const memberProjectId = scope === "project" ? pickerProjectId : undefined;
      return multiple ? (
        <MemberSelect
          multiple
          projectId={memberProjectId}
          value={list}
          onChange={onChange}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_members")}
        />
      ) : (
        <MemberSelect
          projectId={memberProjectId}
          value={asString(value) || null}
          onChange={onChange}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_member")}
        />
      );
    }
    case "labels": {
      if (!pickerProjectId) return <NeedsProjectHint />;
      return (
        <LabelSelect
          projectId={pickerProjectId}
          value={multiple ? list : asString(value) ? [asString(value)] : []}
          onChange={(ids) => onChange(multiple ? ids : (ids[ids.length - 1] ?? ""))}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_labels")}
        />
      );
    }
    case "cycles": {
      if (!multiple)
        return <CycleOrActiveInput projectId={pickerProjectId} value={asString(value)} onChange={onChange} />;
      if (!pickerProjectId) return <NeedsProjectHint />;
      return <ProjectCyclesSelect projectId={pickerProjectId} value={list} onChange={onChange} />;
    }
    case "modules": {
      if (!pickerProjectId) return <NeedsProjectHint />;
      return multiple ? (
        <ModuleSelect
          multiple
          projectId={pickerProjectId}
          value={list}
          onChange={onChange}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_modules")}
        />
      ) : (
        <ModuleSelect
          projectId={pickerProjectId}
          value={asString(value) || null}
          onChange={(moduleId) => onChange(moduleId ?? "")}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_module")}
        />
      );
    }
    case "projects":
      return (
        <ProjectSelect
          multiple
          projectList="all"
          value={list}
          onChange={onChange}
          variant="select-lg"
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.choose_projects")}
        />
      );
    case "github_repositories":
      return (
        <AutomationOptionSelect
          multiple
          allowCustom
          options={repositories.map((repository) => ({ id: repository, label: repository }))}
          value={list}
          onChange={onChange}
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.any_repository")}
        />
      );
    case "fields": {
      const keys = options?.length ? options.map((option) => option.value) : WORK_ITEM_FIELDS;
      const fieldOptions: TAutomationOption[] = keys.map((key) => ({
        id: key,
        label: t(`automation_rules.work_item_fields.${key}`),
      }));
      return (
        <AutomationOptionSelect
          multiple
          options={fieldOptions}
          value={list}
          onChange={onChange}
          disabled={disabled}
          placeholder={placeholder ?? t("automation_rules.editor.any_field")}
        />
      );
    }
    case "number":
      return (
        <div className="w-32">
          <Input
            size="lg"
            type="number"
            value={typeof value === "number" ? String(value) : ""}
            disabled={disabled}
            placeholder={placeholder}
            onChange={(event) => onChange(event.target.value === "" ? undefined : Number(event.target.value))}
          />
        </div>
      );
    case "template":
      return (
        <AutomationTemplateInput
          value={asString(value)}
          onChange={onChange}
          placeholder={placeholder}
          multiline={fieldKey !== "title"}
        />
      );
    case "url":
      return (
        <Input
          size="lg"
          type="url"
          value={asString(value)}
          disabled={disabled}
          placeholder={placeholder ?? "https://"}
          onChange={(event) => onChange(event.target.value)}
        />
      );
    case "schedule":
      return <ScheduleInput value={value} onChange={onChange} />;
    case "date_mode":
      return config && onConfigChange ? <DateModeInput config={config} onConfigChange={onConfigChange} /> : null;
    case "none":
      // a config flag (conditions with no value never render an input)
      return (
        <div className="flex items-center gap-2">
          <Switch
            size="md"
            checked={value === true}
            disabled={disabled}
            onCheckedChange={(checked) => onChange(checked)}
          />
          {label && <span className="text-body-xs-regular text-secondary">{label}</span>}
        </div>
      );
    case "text":
    default:
      if (typeof value === "boolean")
        return (
          <Switch size="md" checked={value} disabled={disabled} onCheckedChange={(checked) => onChange(checked)} />
        );
      return (
        <Input
          size="lg"
          type={fieldKey === "secret" ? "password" : "text"}
          autoComplete={fieldKey === "secret" ? "new-password" : undefined}
          value={asString(value)}
          disabled={disabled}
          placeholder={placeholder}
          onChange={(event) => onChange(event.target.value)}
        />
      );
  }
});
