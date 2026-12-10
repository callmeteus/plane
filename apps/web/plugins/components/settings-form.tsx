/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
import useSWR from "swr";
import { InputField } from "@makeplane/propel/components/input-field";
import { Switch } from "@makeplane/propel/components/switch";
import { Select } from "@plane/blocks/select";
import type { TPluginOption, TPluginSettingField, TPluginSettingsValues } from "@plane/types";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { getPluginUI } from "../registry";
import { usePluginText } from "./use-plugin-text";

export const SECRET_MASK = "••••••••";

type TFieldProps = {
  pluginId: string;
  workspaceSlug: string;
  projectId?: string;
  field: TPluginSettingField;
  values: TPluginSettingsValues;
  onChange: (key: string, value: unknown) => void;
  disabled: boolean;
  error?: string;
};

function FieldFrame(props: {
  label: string;
  hint: string;
  required: boolean;
  error?: string;
  children: React.ReactNode;
}) {
  const { label, hint, required, error, children } = props;
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-body-sm-medium text-primary">
        {label}
        {required && <span className="text-danger-primary"> *</span>}
      </span>
      {children}
      {error ? (
        <span className="text-caption-md-regular text-danger-primary">{error}</span>
      ) : (
        hint && <span className="text-caption-md-regular text-tertiary">{hint}</span>
      )}
    </div>
  );
}

const asString = (value: unknown): string =>
  typeof value === "string" || typeof value === "number" ? String(value) : "";

function OptionSelect(props: TFieldProps & { options: TPluginOption[]; isLoading?: boolean; loadError?: string }) {
  const { pluginId, field, values, onChange, disabled, options, isLoading, loadError, error } = props;
  const text = usePluginText(pluginId);
  const current = asString(values[field.key]);
  const selected = options.find((option) => option.value === current) ?? null;
  const label = (option: TPluginOption) => text.optionLabel(field, option.value, option.label);
  return (
    <FieldFrame
      label={text.fieldLabel(field)}
      hint={text.fieldHint(field)}
      required={field.required}
      error={error ?? loadError}
    >
      <Select<TPluginOption>
        getValues={() => options}
        value={selected}
        onChange={(value) => onChange(field.key, value)}
        getOptionValue={(option) => option.value}
        getOptionLabel={label}
        getOptionDescription={(option) => option.description || undefined}
        showSearch={options.length > 8}
        pinSelected={false}
        disabled={disabled || isLoading}
        placeholder={isLoading ? text.t("plugins.options.loading") : text.t("plugins.options.select")}
        searchPlaceholder={text.t("plugins.options.search")}
        emptyMessage={text.t("plugins.options.empty")}
      >
        <Select.Trigger variant="select-md" disabled={disabled || isLoading}>
          <Select.Value />
        </Select.Trigger>
      </Select>
    </FieldFrame>
  );
}

function DynamicSelect(props: TFieldProps) {
  const { pluginId, workspaceSlug, field, values } = props;
  const text = usePluginText(pluginId);
  const params = useMemo(() => {
    const result: Record<string, string> = {};
    for (const key of field.depends_on) result[key] = asString(values[key]);
    return result;
  }, [field.depends_on, values]);
  const missingDependency = field.depends_on.some((key) => !params[key]);
  const { data, error, isLoading } = useSWR(
    missingDependency || !field.options_source
      ? null
      : ["PLUGIN_OPTIONS", workspaceSlug, pluginId, field.options_source, JSON.stringify(params)],
    () => pluginService.listOptions(workspaceSlug, pluginId, field.options_source as string, params),
    { revalidateOnFocus: false }
  );
  const loadError = error ? ((error as { error?: string })?.error ?? text.t("plugins.options.load_failed")) : undefined;
  // keep the saved value visible while the options load (or when the source no longer lists it)
  const current = asString(values[field.key]);
  const options = data ?? [];
  const withCurrent =
    current && !options.some((option) => option.value === current)
      ? [...options, { value: current, label: current, description: "" }]
      : options;
  return <OptionSelect {...props} options={withCurrent} isLoading={isLoading} loadError={loadError} />;
}

function GenericField(props: TFieldProps) {
  const { pluginId, field, values, onChange, disabled, error } = props;
  const text = usePluginText(pluginId);
  const label = text.fieldLabel(field);
  const hint = text.fieldHint(field);
  const value = values[field.key];

  if (field.kind === "boolean") {
    return (
      <div className="flex items-start justify-between gap-4 rounded-md border border-subtle px-3 py-2.5">
        <div className="flex flex-col gap-1">
          <span className="text-body-sm-medium text-primary">{label}</span>
          {hint && <span className="text-caption-md-regular text-tertiary">{hint}</span>}
        </div>
        <Switch
          size="md"
          checked={value === true}
          onCheckedChange={(checked) => onChange(field.key, checked)}
          disabled={disabled}
          aria-label={label}
        />
      </div>
    );
  }
  if (field.kind === "select") {
    if (field.options_source) return <DynamicSelect {...props} />;
    return <OptionSelect {...props} options={field.options} />;
  }
  const isSecret = field.kind === "secret";
  const isSecretSet = isSecret && value === SECRET_MASK;
  return (
    <InputField
      size="lg"
      orientation="vertical"
      name={field.key}
      label={label}
      required={field.required}
      type={isSecret ? "password" : field.kind === "number" ? "number" : field.kind === "email" ? "email" : "text"}
      value={asString(value)}
      placeholder={field.placeholder || undefined}
      disabled={disabled}
      autoComplete={isSecret ? "new-password" : "off"}
      hint={isSecretSet ? text.t("plugins.secret_set") : hint || undefined}
      error={error}
      min={field.min_value ?? undefined}
      max={field.max_value ?? undefined}
      onFocus={(event) => {
        // replace a saved secret instead of appending to its mask
        if (isSecretSet) event.currentTarget.select();
      }}
      onChange={(event) =>
        onChange(
          field.key,
          field.kind === "number" && event.target.value !== "" ? Number(event.target.value) : event.target.value
        )
      }
    />
  );
}

type TSettingsFormProps = {
  pluginId: string;
  workspaceSlug: string;
  projectId?: string;
  schema: TPluginSettingField[];
  values: TPluginSettingsValues;
  onChange: (values: TPluginSettingsValues) => void;
  disabled: boolean;
  errors?: Record<string, string>;
  /** Keys rendered elsewhere (e.g. `status_map`). */
  exclude?: string[];
};

/** A settings form rendered from a plugin's schema; the plugin's field renderers replace generic controls. */
export function PluginSettingsForm(props: TSettingsFormProps) {
  const { pluginId, workspaceSlug, projectId, schema, values, onChange, disabled, errors, exclude = [] } = props;
  const renderers = getPluginUI(pluginId).fieldRenderers ?? {};
  const handleChange = (key: string, value: unknown) => onChange({ ...values, [key]: value });

  return (
    <div className="flex flex-col gap-4">
      {schema
        .filter((field) => field.kind !== "status_map" && !exclude.includes(field.key))
        .map((field) => {
          const Renderer = renderers[field.key];
          if (Renderer)
            return (
              <Renderer
                key={field.key}
                pluginId={pluginId}
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                field={field}
                value={values[field.key]}
                values={values}
                onChange={(value) => handleChange(field.key, value)}
                disabled={disabled}
                error={errors?.[field.key]}
              />
            );
          return (
            <GenericField
              key={field.key}
              pluginId={pluginId}
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              field={field}
              values={values}
              onChange={handleChange}
              disabled={disabled}
              error={errors?.[field.key]}
            />
          );
        })}
    </div>
  );
}

/** Default values of a schema for keys the stored settings don't have. */
export const withDefaults = (schema: TPluginSettingField[], values: TPluginSettingsValues): TPluginSettingsValues => {
  const result: TPluginSettingsValues = { ...values };
  for (const field of schema) {
    if ((result[field.key] === undefined || result[field.key] === null) && field.default !== null)
      result[field.key] = field.default;
  }
  return result;
};

/** The `fields` errors of an API error response ({ error, fields: { key: message } }). */
export const fieldErrors = (error: unknown): Record<string, string> => {
  const fields = (error as { fields?: unknown })?.fields;
  if (!fields || typeof fields !== "object") return {};
  return Object.fromEntries(Object.entries(fields as Record<string, unknown>).map(([k, v]) => [k, String(v)]));
};

export const errorMessage = (error: unknown, fallback: string): string => {
  const message = (error as { error?: unknown })?.error;
  return typeof message === "string" && message ? message : fallback;
};
