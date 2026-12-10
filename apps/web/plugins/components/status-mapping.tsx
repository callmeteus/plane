/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
import { Select } from "@plane/blocks/select";
import { Loader } from "@plane/blocks/skeleton";
import type { IState, TPluginExternalStatus, TPluginSettingField, TPluginSettingsValues } from "@plane/types";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { errorMessage } from "./settings-form";
import { usePluginText } from "./use-plugin-text";

const AUTOMATIC = "";

type TStateOption = { id: string; name: string; group: string };

type Props = {
  workspaceSlug: string;
  projectId: string;
  pluginId: string;
  pluginName: string;
  field: TPluginSettingField;
  /** The link form values; `paramKeys` are sent so the statuses follow e.g. the board picked in the form. */
  values: TPluginSettingsValues;
  paramKeys: string[];
  onChange: (statusMap: Record<string, string>) => void;
  disabled: boolean;
};

/** External statuses (from the importer) → project states. "Automatic" = same name, else same group, else default. */
export const PluginStatusMapping = observer(function PluginStatusMapping(props: Props) {
  const { workspaceSlug, projectId, pluginId, pluginName, field, values, paramKeys, onChange, disabled } = props;
  const text = usePluginText(pluginId);
  const { getProjectStates } = useProjectState();
  const states: IState[] = getProjectStates(projectId) ?? [];
  const statusMap = (values[field.key] as Record<string, string> | undefined) ?? {};

  const params: Record<string, string> = {};
  for (const key of paramKeys) {
    const value = values[key];
    if (typeof value === "string" || typeof value === "number") params[key] = String(value);
  }
  const { data, error, isLoading } = useSWR(
    ["PLUGIN_STATUSES", workspaceSlug, projectId, pluginId, JSON.stringify(params)],
    () => pluginService.listExternalStatuses(workspaceSlug, projectId, pluginId, params),
    { revalidateOnFocus: false }
  );

  const automatic: TStateOption = { id: AUTOMATIC, name: text.t("plugins.status_map.automatic"), group: "" };
  const stateOptions: TStateOption[] = [automatic, ...states.map((s) => ({ id: s.id, name: s.name, group: s.group }))];

  const setMapping = (status: TPluginExternalStatus, stateId: string) => {
    const next = { ...statusMap };
    if (stateId) next[status.id] = stateId;
    else delete next[status.id];
    onChange(next);
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-col gap-1">
        <span className="text-body-sm-medium text-primary">{text.fieldLabel(field)}</span>
        <span className="text-caption-md-regular text-tertiary">{text.t("plugins.status_map.description")}</span>
      </div>
      {isLoading ? (
        <Loader className="space-y-2">
          <Loader.Item height="36px" />
          <Loader.Item height="36px" />
        </Loader>
      ) : error ? (
        <p className="text-caption-md-regular text-danger-primary">
          {errorMessage(error, text.t("plugins.status_map.load_failed"))}
        </p>
      ) : !data?.length ? (
        <p className="text-caption-md-regular text-tertiary">{text.t("plugins.status_map.empty")}</p>
      ) : (
        <div className="overflow-hidden rounded-md border border-subtle">
          <div className="grid grid-cols-2 gap-4 border-b border-subtle bg-layer-2 px-3 py-2 text-caption-md-medium text-tertiary">
            <span>{text.t("plugins.status_map.external", { name: pluginName })}</span>
            <span>{text.t("plugins.status_map.state")}</span>
          </div>
          {data.map((status) => {
            const selected =
              stateOptions.find((option) => option.id === (statusMap[status.id] ?? AUTOMATIC)) ?? automatic;
            return (
              <div
                key={status.id}
                className="grid grid-cols-2 items-center gap-4 border-b border-subtle px-3 py-1.5 last:border-b-0"
              >
                <span className="truncate text-body-xs-regular text-primary">{status.name}</span>
                <Select<TStateOption>
                  getValues={() => stateOptions}
                  value={selected}
                  onChange={(stateId) => {
                    const status_ = data.find((s) => s.id === status.id);
                    if (status_) setMapping(status_, stateId);
                  }}
                  getOptionValue={(option) => option.id}
                  getOptionLabel={(option) => option.name}
                  showSearch={stateOptions.length > 8}
                  pinSelected={false}
                  disabled={disabled}
                >
                  <Select.Trigger variant="select-md" disabled={disabled}>
                    <Select.Value />
                  </Select.Trigger>
                </Select>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
});
