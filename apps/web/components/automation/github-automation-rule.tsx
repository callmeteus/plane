/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { ReactNode } from "react";
import { StateOutline } from "@makeplane/propel/icons";
// plane imports
import { EIconSize } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { StateGroupIcon } from "@plane/blocks/icons";
import { Select } from "@plane/blocks/select";
import type {
  IState,
  TProjectGitHubAutomationPayload,
  TProjectGitHubAutomationStateGroup,
  TProjectGitHubAutomationTrigger,
} from "@plane/types";

export const GITHUB_AUTOMATION_TRIGGERS: TProjectGitHubAutomationTrigger[] = [
  "branch_created",
  "commit_pushed",
  "pull_request_opened",
  "pull_request_draft",
  "pull_request_ready_for_review",
  "pull_request_merged",
  "pull_request_closed",
  "pull_request_reopened",
];

const STATE_GROUP_KEYS: TProjectGitHubAutomationStateGroup[] = [
  "backlog",
  "unstarted",
  "started",
  "completed",
  "cancelled",
];

type TConditionMode = "any" | "states" | "groups";

type TOption = { id: string; label: string };

type TGroupOption = { id: TProjectGitHubAutomationStateGroup; label: string };

const conditionModeOf = (value: TProjectGitHubAutomationPayload): TConditionMode => {
  if (value.from_state_ids.length > 0) return "states";
  if (value.from_state_groups.length > 0) return "groups";
  return "any";
};

type Props = {
  value: TProjectGitHubAutomationPayload;
  states: IState[];
  disabled: boolean;
  /** Fired with the fields that changed. */
  onChange: (data: Partial<TProjectGitHubAutomationPayload>) => void;
  /** Leading control, e.g. the enable switch. */
  leading?: ReactNode;
  /** Trailing actions, e.g. reorder / delete or save / cancel. */
  actions?: ReactNode;
};

/** One GitHub automation rule as a sentence: "When [trigger] and the work item is in [states], move it to [state]". */
export function GitHubAutomationRule(props: Props) {
  const { value, states, disabled, onChange, leading, actions } = props;
  const { t } = useTranslation();
  // The picker is shown as soon as a mode is chosen, before anything is picked (and saved)
  const [mode, setMode] = useState<TConditionMode>(() => conditionModeOf(value));

  const triggerOptions: TOption[] = GITHUB_AUTOMATION_TRIGGERS.map((trigger) => ({
    id: trigger,
    label: t(`project_settings.automations.github.triggers.${trigger}`),
  }));
  const modeOptions: TOption[] = [
    { id: "any", label: t("project_settings.automations.github.condition.any") },
    { id: "states", label: t("project_settings.automations.github.condition.states") },
    { id: "groups", label: t("project_settings.automations.github.condition.groups") },
  ];
  const groupOptions: TGroupOption[] = STATE_GROUP_KEYS.map((group) => ({
    id: group,
    label: t(`workspace_projects.state.${group}`),
  }));
  const statesById = new Map(states.map((state) => [state.id, state]));
  const selectedTrigger = triggerOptions.find((option) => option.id === value.trigger) ?? null;
  const selectedMode = modeOptions.find((option) => option.id === mode) ?? null;
  const selectedStates = value.from_state_ids
    .map((id) => statesById.get(id))
    .filter((state): state is IState => !!state);
  const selectedGroups = groupOptions.filter((option) => value.from_state_groups.includes(option.id));
  const targetState = statesById.get(value.to_state_id) ?? null;

  const handleModeChange = (next: TConditionMode) => {
    setMode(next);
    // "any" applies right away; states / groups apply once something is picked
    if (next === "any" && (value.from_state_ids.length > 0 || value.from_state_groups.length > 0))
      onChange({ from_state_ids: [], from_state_groups: [] });
  };

  const stateIcon = (state: IState) => (
    <StateGroupIcon stateGroup={state.group} color={state.color} size={EIconSize.LG} />
  );

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-layer-1 p-3 sm:flex-row sm:items-start">
      {leading && <div className="flex shrink-0 items-center sm:pt-1">{leading}</div>}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-2 text-body-xs-regular text-secondary">
        <span>{t("project_settings.automations.github.sentence.when")}</span>
        <div className="w-full min-w-0 sm:w-64">
          <Select<TOption>
            getValues={() => triggerOptions}
            value={selectedTrigger}
            onChange={(id) => onChange({ trigger: id as TProjectGitHubAutomationTrigger })}
            getOptionValue={(option) => option.id}
            getOptionLabel={(option) => option.label}
            showSearch={false}
            pinSelected={false}
            disabled={disabled}
          >
            <Select.Trigger variant="select-md" disabled={disabled}>
              <Select.Value />
            </Select.Trigger>
          </Select>
        </div>
        <span>{t("project_settings.automations.github.sentence.condition")}</span>
        <div className="w-full min-w-0 sm:w-40">
          <Select<TOption>
            getValues={() => modeOptions}
            value={selectedMode}
            onChange={(id) => handleModeChange(id as TConditionMode)}
            getOptionValue={(option) => option.id}
            getOptionLabel={(option) => option.label}
            showSearch={false}
            pinSelected={false}
            disabled={disabled}
          >
            <Select.Trigger variant="select-md" disabled={disabled}>
              <Select.Value />
            </Select.Trigger>
          </Select>
        </div>
        {mode === "states" && (
          <div className="w-full min-w-0 sm:w-56">
            <Select<IState>
              multiple
              getValues={() => states}
              value={selectedStates}
              onChange={(ids) => onChange({ from_state_ids: ids, from_state_groups: [] })}
              getOptionValue={(state) => state.id}
              getOptionLabel={(state) => state.name}
              getOptionIcon={stateIcon}
              pinSelected={false}
              disabled={disabled}
              placeholder={t("project_settings.automations.github.condition.pick_states")}
            >
              <Select.Trigger variant="select-md" disabled={disabled}>
                <Select.Value<IState>>
                  {(selected) =>
                    selected.length > 0 ? (
                      <span className="truncate">{selected.map((state) => state.name).join(", ")}</span>
                    ) : (
                      <span className="truncate text-placeholder">
                        {t("project_settings.automations.github.condition.pick_states")}
                      </span>
                    )
                  }
                </Select.Value>
              </Select.Trigger>
            </Select>
          </div>
        )}
        {mode === "groups" && (
          <div className="w-full min-w-0 sm:w-56">
            <Select<TGroupOption>
              multiple
              getValues={() => groupOptions}
              value={selectedGroups}
              onChange={(ids) =>
                onChange({ from_state_groups: ids as TProjectGitHubAutomationStateGroup[], from_state_ids: [] })
              }
              getOptionValue={(option) => option.id}
              getOptionLabel={(option) => option.label}
              getOptionIcon={(option) => <StateGroupIcon stateGroup={option.id} size={EIconSize.LG} />}
              showSearch={false}
              pinSelected={false}
              disabled={disabled}
              placeholder={t("project_settings.automations.github.condition.pick_groups")}
            >
              <Select.Trigger variant="select-md" disabled={disabled}>
                <Select.Value<TGroupOption>>
                  {(selected) =>
                    selected.length > 0 ? (
                      <span className="truncate">{selected.map((option) => option.label).join(", ")}</span>
                    ) : (
                      <span className="truncate text-placeholder">
                        {t("project_settings.automations.github.condition.pick_groups")}
                      </span>
                    )
                  }
                </Select.Value>
              </Select.Trigger>
            </Select>
          </div>
        )}
        <span>{t("project_settings.automations.github.sentence.move_to")}</span>
        <div className="w-full min-w-0 sm:w-48">
          <Select<IState>
            getValues={() => states}
            value={targetState}
            onChange={(id) => onChange({ to_state_id: id })}
            getOptionValue={(state) => state.id}
            getOptionLabel={(state) => state.name}
            getOptionIcon={stateIcon}
            pinSelected={false}
            disabled={disabled}
            placeholder={t("project_settings.automations.github.target_placeholder")}
          >
            <Select.Trigger variant="select-md" disabled={disabled}>
              {targetState ? (
                <>
                  {stateIcon(targetState)}
                  <span className="grow truncate">{targetState.name}</span>
                </>
              ) : (
                <>
                  <StateOutline className="h-3.5 w-3.5 text-secondary" />
                  <span className="grow truncate text-placeholder">
                    {t("project_settings.automations.github.target_placeholder")}
                  </span>
                </>
              )}
            </Select.Trigger>
          </Select>
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-1 self-end sm:self-start">{actions}</div>}
    </div>
  );
}
