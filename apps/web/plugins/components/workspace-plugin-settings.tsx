/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { mutate } from "swr";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { setToast } from "@plane/blocks/toast";
import type { TPluginSettingsValues, TWorkspacePlugin } from "@plane/types";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { getPluginUI } from "../registry";
import { PluginIcon } from "./plugin-icon";
import { errorMessage, fieldErrors, PluginSettingsForm, withDefaults } from "./settings-form";
import { usePluginText } from "./use-plugin-text";

export const workspacePluginsKey = (workspaceSlug: string) => `WORKSPACE_PLUGINS_${workspaceSlug}`;
export const workspacePluginKey = (workspaceSlug: string, pluginId: string) =>
  `WORKSPACE_PLUGIN_${workspaceSlug}_${pluginId}`;

type Props = {
  workspaceSlug: string;
  plugin: TWorkspacePlugin;
};

/** A plugin's workspace settings: enable switch, the settings form (from the schema), connection test and save. */
export function WorkspacePluginSettings(props: Props) {
  const { workspaceSlug, plugin } = props;
  const text = usePluginText(plugin.id);
  const { t } = text;
  const schema = plugin.workspace_settings_schema;
  const canEdit = plugin.can_edit;
  const [values, setValues] = useState<TPluginSettingsValues>(() => withDefaults(schema, plugin.settings));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [isToggling, setIsToggling] = useState(false);
  const Extra = getPluginUI(plugin.id).WorkspaceSettingsExtra;

  useEffect(() => {
    setValues(withDefaults(schema, plugin.settings));
  }, [plugin.settings, schema]);

  const refresh = async (updated: TWorkspacePlugin) => {
    await mutate(workspacePluginKey(workspaceSlug, plugin.id), updated, { revalidate: false });
    await mutate(workspacePluginsKey(workspaceSlug));
  };

  const handleSave = async () => {
    setIsSaving(true);
    setErrors({});
    try {
      const updated = await pluginService.updateWorkspacePlugin(workspaceSlug, plugin.id, { settings: values });
      await refresh(updated);
      setToast({ type: "success", title: t("plugins.workspace.saved") });
    } catch (error) {
      setErrors(fieldErrors(error));
      setToast({ type: "error", title: t("plugins.workspace.save_failed"), message: errorMessage(error, "") });
    } finally {
      setIsSaving(false);
    }
  };

  const handleTest = async () => {
    setIsTesting(true);
    setErrors({});
    try {
      const result = await pluginService.testWorkspacePlugin(workspaceSlug, plugin.id, values);
      setToast({ type: "success", title: t("plugins.workspace.test_success"), message: result.message });
    } catch (error) {
      setErrors(fieldErrors(error));
      setToast({
        type: "error",
        title: t("plugins.workspace.test_failed"),
        message: errorMessage(error, ""),
      });
    } finally {
      setIsTesting(false);
    }
  };

  const handleToggle = async (isEnabled: boolean) => {
    setIsToggling(true);
    try {
      // enabling saves the form too, so a first setup is one click
      const updated = await pluginService.updateWorkspacePlugin(workspaceSlug, plugin.id, {
        is_enabled: isEnabled,
        ...(isEnabled ? { settings: values } : {}),
      });
      await refresh(updated);
    } catch (error) {
      setErrors(fieldErrors(error));
      setToast({ type: "error", title: t("plugins.workspace.save_failed"), message: errorMessage(error, "") });
    } finally {
      setIsToggling(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <SettingsBoxedControlItem
        icon={<PluginIcon pluginId={plugin.id} />}
        title={text.name(plugin)}
        description={text.description(plugin)}
        control={
          <Switch
            size="md"
            checked={plugin.is_enabled}
            onCheckedChange={(checked) => void handleToggle(checked)}
            disabled={!canEdit || isToggling}
            aria-label={t("plugins.workspace.enable_label")}
          />
        }
      />
      {!canEdit && <p className="text-caption-md-regular text-tertiary">{t("plugins.workspace.read_only")}</p>}
      {schema.length > 0 && (
        <div className="flex flex-col gap-4">
          <h4 className="text-body-sm-medium text-primary">{t("plugins.workspace.settings_title")}</h4>
          <PluginSettingsForm
            pluginId={plugin.id}
            workspaceSlug={workspaceSlug}
            schema={schema}
            values={values}
            onChange={setValues}
            disabled={!canEdit || isSaving}
            errors={errors}
          />
          {canEdit && (
            <div className="flex items-center gap-2">
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("plugins.workspace.save")}
                loading={isSaving}
                onClick={() => void handleSave()}
              />
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                label={t("plugins.workspace.test_connection")}
                loading={isTesting}
                onClick={() => void handleTest()}
              />
            </div>
          )}
        </div>
      )}
      {Extra && <Extra workspaceSlug={workspaceSlug} plugin={plugin} canEdit={canEdit} />}
      <p className="text-caption-md-regular text-tertiary">
        {t("plugins.workspace.version", { version: plugin.version })}
      </p>
    </div>
  );
}
