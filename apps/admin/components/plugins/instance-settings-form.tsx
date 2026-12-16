/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
// plane internal packages
import { Button } from "@makeplane/propel/components/button";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Icon } from "@makeplane/propel/components/icon";
import { InputField } from "@makeplane/propel/components/input-field";
import { Select, SelectContent, SelectItem, SelectList, SelectTrigger } from "@makeplane/propel/components/select";
import { HideOutline, ShowOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { InstanceService } from "@plane/services";
import type { TInstancePluginDetail, TPluginSettingField, TPluginSettingsValues } from "@plane/types";
// components
import { ExternalApplicationFeatureRow } from "@/components/external-applications/feature-row";
// local imports
import { SECRET_MASK, changedValues, errorMessage, fieldErrors } from "./helpers";

const instanceService = new InstanceService();

const asString = (value: unknown): string =>
  typeof value === "string" || typeof value === "number" ? String(value) : "";

type TFieldProps = {
  field: TPluginSettingField;
  value: unknown;
  onChange: (value: unknown) => void;
  disabled: boolean;
  error?: string;
};

function SecretVisibilityToggle(props: { visible: boolean; onToggle: () => void }) {
  const { visible, onToggle } = props;
  return (
    <IconButton
      variant="ghost"
      size="sm"
      aria-label={visible ? "Hide value" : "Show value"}
      aria-pressed={visible}
      icon={<Icon icon={visible ? HideOutline : ShowOutline} />}
      onClick={onToggle}
    />
  );
}

function SelectSettingField(props: TFieldProps) {
  const { field, value, onChange, disabled, error } = props;
  const labelId = useId();
  const items = Object.fromEntries(field.options.map((option) => [option.value, option.label]));
  return (
    <div className="flex flex-col gap-1">
      <span id={labelId} className="text-body-xs-medium text-primary">
        {field.label}
        {field.required && <span className="text-danger-primary"> *</span>}
      </span>
      <Select items={items} value={asString(value) || null} onValueChange={(next) => onChange(next ?? "")}>
        <SelectTrigger
          variant="secondary"
          size="lg"
          placeholder={field.placeholder || "Select an option"}
          aria-labelledby={labelId}
          disabled={disabled}
        />
        <SelectContent>
          <SelectList>
            {field.options.map((option) => (
              <SelectItem key={option.value} value={option.value} label={option.label} size="lg" />
            ))}
          </SelectList>
        </SelectContent>
      </Select>
      {error ? (
        <span className="text-caption-md-regular text-danger-primary">{error}</span>
      ) : (
        field.hint && <span className="text-caption-md-regular text-tertiary">{field.hint}</span>
      )}
    </div>
  );
}

function InputSettingField(props: TFieldProps) {
  const { field, value, onChange, disabled, error } = props;
  const [isSecretVisible, setIsSecretVisible] = useState(false);
  const isSecret = field.kind === "secret";
  const isSecretSet = isSecret && value === SECRET_MASK;
  const isNumber = field.kind === "number";
  const bounds =
    isNumber && (field.min_value !== null || field.max_value !== null)
      ? `Between ${field.min_value ?? "…"} and ${field.max_value ?? "…"}.`
      : "";
  const hint = isSecretSet ? "Saved. Type a new value to replace it, or clear it to remove it." : field.hint;
  return (
    <InputField
      size="lg"
      orientation="vertical"
      name={field.key}
      label={field.label}
      required={field.required}
      type={isSecret && !isSecretVisible ? "password" : isNumber ? "number" : field.kind === "email" ? "email" : "text"}
      value={asString(value)}
      placeholder={field.placeholder || (isNumber && field.default !== null ? String(field.default) : undefined)}
      disabled={disabled}
      autoComplete={isSecret ? "new-password" : "off"}
      hint={[hint, bounds].filter(Boolean).join(" ") || undefined}
      error={error}
      min={field.min_value ?? undefined}
      max={field.max_value ?? undefined}
      onFocus={(event) => {
        // replace a saved secret instead of appending to its mask
        if (isSecretSet) event.currentTarget.select();
      }}
      onChange={(event) =>
        onChange(isNumber && event.target.value !== "" ? Number(event.target.value) : event.target.value)
      }
      endIcon={
        isSecret && !isSecretSet ? (
          <SecretVisibilityToggle visible={isSecretVisible} onToggle={() => setIsSecretVisible((v) => !v)} />
        ) : undefined
      }
    />
  );
}

type Props = {
  plugin: TInstancePluginDetail;
  onSaved: (plugin: TInstancePluginDetail) => void;
};

/**
 * The plugin's instance options, rendered from its `instance_settings_schema` and saved with one button. Only the
 * changed values are sent; a saved secret comes back masked and stays unless it is replaced or cleared.
 */
export function PluginInstanceSettingsForm(props: Props) {
  const { plugin, onSaved } = props;
  // states
  const [values, setValues] = useState<TPluginSettingsValues>(plugin.settings);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = useState(false);
  // derived values
  const schema = plugin.instance_settings_schema;
  const changed = changedValues(values, plugin.settings);
  const booleanFields = schema.filter((field) => field.kind === "boolean");
  const otherFields = schema.filter((field) => field.kind !== "boolean" && field.kind !== "status_map");

  const handleChange = (key: string, value: unknown) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => {
      if (!(key in current)) return current;
      const next = { ...current };
      delete next[key];
      return next;
    });
  };

  const handleSave = async () => {
    if (!changed) return;
    setIsSaving(true);
    try {
      const updated = await instanceService.updatePluginSettings(plugin.id, { settings: changed });
      setValues(updated.settings);
      setErrors({});
      onSaved(updated);
      setToast({ type: "success", title: `${plugin.name} options saved` });
    } catch (error) {
      setErrors(fieldErrors(error));
      setToast({
        type: "error",
        title: "Could not save the options",
        message: errorMessage(error, "Try again."),
      });
    } finally {
      setIsSaving(false);
    }
  };

  if (!schema.length) return <p className="text-body-xs-regular text-tertiary">This plugin has no instance options.</p>;

  return (
    <form
      className="flex max-w-2xl flex-col gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        void handleSave();
      }}
    >
      {otherFields.length > 0 && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {otherFields.map((field) => {
            const fieldProps: TFieldProps = {
              field,
              value: values[field.key],
              onChange: (value) => handleChange(field.key, value),
              disabled: isSaving,
              error: errors[field.key],
            };
            return field.kind === "select" ? (
              <SelectSettingField key={field.key} {...fieldProps} />
            ) : (
              <InputSettingField key={field.key} {...fieldProps} />
            );
          })}
        </div>
      )}
      {booleanFields.length > 0 && (
        <div className="flex flex-col gap-3">
          {booleanFields.map((field) => (
            <ExternalApplicationFeatureRow
              key={field.key}
              title={field.label}
              description={
                errors[field.key] ? <span className="text-danger-primary">{errors[field.key]}</span> : field.hint
              }
              toggle={{
                checked: values[field.key] === true,
                onCheckedChange: (checked) => handleChange(field.key, checked),
                disabled: isSaving,
              }}
            />
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="submit"
          variant="primary"
          size="md"
          stretch="auto"
          loading={isSaving}
          disabled={!changed}
          label={isSaving ? "Saving" : "Save changes"}
        />
        {changed && !isSaving && (
          <Button
            type="button"
            variant="secondary"
            size="md"
            stretch="auto"
            onClick={() => {
              setValues(plugin.settings);
              setErrors({});
            }}
            label="Discard"
          />
        )}
      </div>
    </form>
  );
}
