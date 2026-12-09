/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TAutomationConfigField } from "@plane/types";
// local imports
import type { TAutomationConfig } from "./helpers";
import { configFieldLabel, isMultiConfigField, translateOr } from "./helpers";
import { AutomationValueInput } from "./value-input";

type Props = {
  fields: TAutomationConfigField[];
  config: TAutomationConfig;
  onChange: (config: TAutomationConfig) => void;
  /** Trigger fields read "empty = any"; action fields don't. */
  section: "trigger" | "action";
  /** Action type, for the actions that accept a state group instead of a state. */
  actionType?: string;
};

// actions whose target may be `{ state_group }` instead of `{ state_id }` (workspace rules)
const STATE_GROUP_ACTIONS = new Set(["set_state", "set_parent_state"]);

/**
 * The form of a trigger or action, generated from its catalog `config_fields`: one labelled input per
 * field, picked by the field's value kind (see `AutomationValueInput`).
 */
export const AutomationConfigFields = observer(function AutomationConfigFields(props: Props) {
  const { fields, config, onChange, section, actionType } = props;
  const { t } = useTranslation();
  const keys = new Set(fields.map((field) => field.key));
  // `state_id` and `state_group` are alternatives of one target; the state picker handles both
  // a `date_mode` input already edits `date` and `days` (set_date), so they aren't shown twice
  const hasDateMode = fields.some((field) => field.kind === "date_mode");
  const visibleFields = fields.filter(
    (field) =>
      !(field.key === "state_group" && keys.has("state_id")) &&
      !(hasDateMode && (field.key === "date" || field.key === "days"))
  );
  if (visibleFields.length === 0) return null;

  const update = (changes: TAutomationConfig) => onChange({ ...config, ...changes });

  return (
    <div className="flex flex-col gap-3">
      {visibleFields.map((field) => {
        const multiple = isMultiConfigField(field);
        const label = configFieldLabel(t, field.key);
        const hint = translateOr(
          t,
          `automation_rules.config_hints.${field.key}`,
          section === "trigger" && multiple && !field.required ? t("automation_rules.editor.empty_means_any") : ""
        );
        const isFlag = field.kind === "none" && !field.options?.length;
        return (
          <div key={field.key} className="flex flex-col gap-1.5">
            {!isFlag && (
              <span className="text-caption-md-medium text-secondary">
                {label}
                {field.required && <span className="text-danger-primary"> *</span>}
              </span>
            )}
            <AutomationValueInput
              // a single choice among catalog options (e.g. set_date.field) renders as an option select
              kind={field.kind === "fields" && !multiple && field.options?.length ? "text" : field.kind}
              fieldKey={field.key}
              multiple={multiple}
              options={field.options}
              value={config[field.key]}
              onChange={(value) => update({ [field.key]: value })}
              config={config}
              onConfigChange={update}
              label={isFlag ? label : undefined}
              allowStateGroup={keys.has("state_group") || (!!actionType && STATE_GROUP_ACTIONS.has(actionType))}
            />
            {hint && <p className="text-caption-md-regular text-tertiary">{hint}</p>}
          </div>
        );
      })}
    </div>
  );
});
