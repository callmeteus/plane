/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { mutate } from "swr";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import type { TPluginLinkStatus, TPluginSettingsValues, TProjectPluginDetail } from "@plane/types";
import { renderFormattedDate, renderFormattedTime } from "@plane/utils";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { getPluginUI } from "../registry";
import { PluginIcon } from "./plugin-icon";
import { errorMessage, fieldErrors, PluginSettingsForm, withDefaults } from "./settings-form";
import { PluginStatusMapping } from "./status-mapping";
import { PluginSyncRuns, runsKey } from "./sync-runs";
import { usePluginText } from "./use-plugin-text";

export const projectPluginsKey = (workspaceSlug: string, projectId: string) =>
  `PROJECT_PLUGINS_${workspaceSlug}_${projectId}`;
export const projectPluginKey = (workspaceSlug: string, projectId: string, pluginId: string) =>
  `PROJECT_PLUGIN_${workspaceSlug}_${projectId}_${pluginId}`;

const STATUS_VARIANT: Record<TPluginLinkStatus, "success" | "warning" | "danger" | "neutral" | "info"> = {
  idle: "neutral",
  syncing: "info",
  success: "success",
  partial: "warning",
  error: "danger",
};

const formatDateTime = (value: string | null) =>
  value ? `${renderFormattedDate(value)} ${renderFormattedTime(value)}` : null;

type Props = {
  workspaceSlug: string;
  projectId: string;
  plugin: TProjectPluginDetail;
  canEdit: boolean;
  /** Where to go after unlinking. */
  onUnlinked: () => void;
};

/** A project's link to a plugin: link settings, status mapping, sync now, last sync and the run history. */
export function ProjectPluginSettings(props: Props) {
  const { workspaceSlug, projectId, plugin, canEdit, onUnlinked } = props;
  const text = usePluginText(plugin.id);
  const { t } = text;
  const link = plugin.link;
  const schema = plugin.project_settings_schema;
  const statusMapField = schema.find((field) => field.kind === "status_map");
  const paramKeys = useMemo(
    () => schema.filter((f) => ["select", "text", "url"].includes(f.kind)).map((f) => f.key),
    [schema]
  );
  const [values, setValues] = useState<TPluginSettingsValues>(() => withDefaults(schema, link?.settings ?? {}));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [isUnlinkOpen, setIsUnlinkOpen] = useState(false);
  const [isUnlinking, setIsUnlinking] = useState(false);
  const Extra = getPluginUI(plugin.id).ProjectSettingsExtra;
  const pluginName = text.name(plugin);

  useEffect(() => {
    setValues(withDefaults(schema, link?.settings ?? {}));
  }, [link?.settings, schema]);

  const refresh = async (updated?: TProjectPluginDetail) => {
    await mutate(projectPluginKey(workspaceSlug, projectId, plugin.id), updated);
    await mutate(projectPluginsKey(workspaceSlug, projectId));
    await mutate(runsKey(workspaceSlug, projectId, plugin.id, 1));
  };

  const save = async (data: { is_enabled?: boolean; settings: TPluginSettingsValues }, successTitle: string) => {
    setIsSaving(true);
    setErrors({});
    try {
      const updated = await pluginService.saveProjectPlugin(workspaceSlug, projectId, plugin.id, data);
      await refresh(updated);
      setToast({ type: "success", title: successTitle });
    } catch (error) {
      setErrors(fieldErrors(error));
      const field = (error as { field?: string })?.field;
      if (field) setErrors((current) => ({ ...current, [field]: errorMessage(error, "") }));
      setToast({ type: "error", title: t("plugins.project.save_failed"), message: errorMessage(error, "") });
    } finally {
      setIsSaving(false);
    }
  };

  const handleSyncNow = async () => {
    setIsSyncing(true);
    try {
      await pluginService.syncNow(workspaceSlug, projectId, plugin.id);
      setToast({ type: "success", title: t("plugins.project.sync_queued") });
      await refresh();
    } catch (error) {
      setToast({ type: "error", title: errorMessage(error, t("plugins.project.sync_failed")) });
    } finally {
      setIsSyncing(false);
    }
  };

  const handleUnlink = async () => {
    setIsUnlinking(true);
    try {
      await pluginService.unlinkProjectPlugin(workspaceSlug, projectId, plugin.id);
      await refresh();
      setIsUnlinkOpen(false);
      onUnlinked();
    } catch (error) {
      setToast({ type: "error", title: errorMessage(error, t("plugins.project.save_failed")) });
    } finally {
      setIsUnlinking(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <SettingsBoxedControlItem
        icon={<PluginIcon pluginId={plugin.id} />}
        title={pluginName}
        description={text.description(plugin)}
        titleAccessory={
          link ? (
            <Badge
              size="sm"
              variant={link.is_syncing ? "info" : STATUS_VARIANT[link.status]}
              label={t(`plugins.project.status.${link.is_syncing ? "syncing" : link.status}`)}
            />
          ) : undefined
        }
        control={
          link ? (
            <Switch
              size="md"
              checked={link.is_enabled}
              onCheckedChange={(checked) =>
                void save(
                  { is_enabled: checked, settings: values },
                  checked ? t("plugins.project.resumed") : t("plugins.project.paused")
                )
              }
              disabled={!canEdit || isSaving}
              aria-label={t("plugins.project.sync_enabled")}
            />
          ) : undefined
        }
      />

      {link && (
        <div className="grid grid-cols-1 gap-3 rounded-lg border border-subtle px-4 py-3 text-body-xs-regular sm:grid-cols-3">
          <div className="flex flex-col gap-0.5">
            <span className="text-caption-md-regular text-tertiary">{t("plugins.project.last_sync")}</span>
            <span className="text-primary">{formatDateTime(link.last_sync_at) ?? t("plugins.project.never")}</span>
          </div>
          <div className="flex flex-col gap-0.5">
            <span className="text-caption-md-regular text-tertiary">{t("plugins.project.next_sync")}</span>
            <span className="text-primary">
              {link.is_enabled ? (formatDateTime(link.next_sync_at) ?? "—") : t("plugins.project.status.paused")}
            </span>
          </div>
          <div className="flex flex-col gap-0.5">
            <span className="text-caption-md-regular text-tertiary">{t("plugins.project.imported_label")}</span>
            <span className="text-primary">{t("plugins.project.imported", { count: link.imported_count })}</span>
          </div>
          {link.last_error && (
            <p className="text-caption-md-regular break-words text-danger-primary sm:col-span-3">{link.last_error}</p>
          )}
          {canEdit && (
            <div className="sm:col-span-3">
              <Button
                variant="secondary"
                size="sm"
                stretch="auto"
                label={t("plugins.project.sync_now")}
                loading={isSyncing}
                disabled={!link.is_enabled || link.is_syncing}
                onClick={() => void handleSyncNow()}
              />
            </div>
          )}
        </div>
      )}

      <p className="text-caption-md-regular text-tertiary">{t("plugins.project.one_way_note", { name: pluginName })}</p>

      <div className="flex flex-col gap-4">
        <h4 className="text-body-sm-medium text-primary">{t("plugins.project.settings_title")}</h4>
        <PluginSettingsForm
          pluginId={plugin.id}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          schema={schema}
          values={values}
          onChange={setValues}
          disabled={!canEdit || isSaving}
          errors={errors}
        />
        {statusMapField && (
          <PluginStatusMapping
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            pluginId={plugin.id}
            pluginName={pluginName}
            field={statusMapField}
            values={values}
            paramKeys={paramKeys}
            onChange={(statusMap) => setValues((current) => ({ ...current, [statusMapField.key]: statusMap }))}
            disabled={!canEdit || isSaving}
          />
        )}
        {errors[statusMapField?.key ?? "status_map"] && (
          <p className="text-caption-md-regular text-danger-primary">{errors[statusMapField?.key ?? "status_map"]}</p>
        )}
        {Extra && (
          <Extra
            workspaceSlug={workspaceSlug}
            projectId={projectId}
            plugin={plugin}
            values={values}
            onChange={setValues}
            canEdit={canEdit}
          />
        )}
        {canEdit && (
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              label={link ? t("plugins.project.save") : t("plugins.project.link")}
              loading={isSaving}
              onClick={() =>
                void save({ settings: values }, link ? t("plugins.project.saved") : t("plugins.project.linked"))
              }
            />
            {link && (
              <Button
                variant="danger-outline"
                size="md"
                stretch="auto"
                label={t("plugins.project.unlink")}
                onClick={() => setIsUnlinkOpen(true)}
              />
            )}
          </div>
        )}
      </div>

      {link && <PluginSyncRuns workspaceSlug={workspaceSlug} projectId={projectId} pluginId={plugin.id} />}

      <ConfirmDialog
        isOpen={isUnlinkOpen}
        handleClose={() => setIsUnlinkOpen(false)}
        handleSubmit={handleUnlink}
        isSubmitting={isUnlinking}
        title={t("plugins.project.unlink_title", { name: pluginName })}
        content={t("plugins.project.unlink_description", { name: pluginName })}
      />
    </div>
  );
}

/** Shown when the workspace has not enabled the plugin yet. */
export function ProjectPluginNotEnabled(props: {
  workspaceSlug: string;
  pluginName: string;
  isWorkspaceAdmin: boolean;
}) {
  const { workspaceSlug, pluginName, isWorkspaceAdmin } = props;
  const text = usePluginText("");
  return (
    <div className="flex flex-col items-start gap-2 rounded-lg border border-subtle px-4 py-3">
      <p className="text-body-xs-regular text-secondary">
        {text.t("plugins.project.not_enabled", { name: pluginName })}
      </p>
      {isWorkspaceAdmin ? (
        <Link
          href={`/${workspaceSlug}/settings/integrations/`}
          className="text-body-xs-medium text-accent-primary hover:underline"
        >
          {text.t("plugins.project.go_to_workspace")}
        </Link>
      ) : (
        <p className="text-caption-md-regular text-tertiary">{text.t("plugins.project.ask_admin")}</p>
      )}
    </div>
  );
}
