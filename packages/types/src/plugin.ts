/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** Kinds of a plugin settings field (see `plane/plugins/base.py`). */
export type TPluginSettingKind = "text" | "secret" | "url" | "email" | "select" | "boolean" | "number" | "status_map";

export type TPluginOption = {
  value: string;
  label: string;
  description: string;
};

/** One field of a plugin settings schema. `label` / `hint` are English; the web app shows the translation when the
 * locale has one (see `apps/web/plugins/README.md`). */
export type TPluginSettingField = {
  key: string;
  kind: TPluginSettingKind;
  label: string;
  hint: string;
  required: boolean;
  default: unknown;
  placeholder: string;
  options: TPluginOption[];
  options_source: string | null;
  depends_on: string[];
  min_value: number | null;
  max_value: number | null;
};

export type TPluginCapability = "importer";

export type TPluginManifest = {
  id: string;
  name: string;
  description: string;
  version: string;
  icon: string;
  capabilities: TPluginCapability[];
  workspace_settings_schema: TPluginSettingField[];
  project_settings_schema: TPluginSettingField[];
};

export type TPluginSettingsValues = Record<string, unknown>;

/** GET /api/instances/plugins/ */
export type TInstancePlugin = TPluginManifest & { is_enabled: boolean };

/** GET /api/workspaces/:slug/plugins/ — secrets come back as a mask ("••••••••") or "". */
export type TWorkspacePlugin = TPluginManifest & {
  is_enabled: boolean;
  is_configured: boolean;
  settings: TPluginSettingsValues;
  secrets_set: string[];
  can_edit: boolean;
  updated_at: string | null;
};

export type TPluginLinkStatus = "idle" | "syncing" | "success" | "partial" | "error";

export type TProjectPluginLink = {
  id: string;
  plugin_id: string;
  is_enabled: boolean;
  settings: TPluginSettingsValues;
  secrets_set: string[];
  status: TPluginLinkStatus;
  is_syncing: boolean;
  last_sync_at: string | null;
  last_error: string | null;
  next_sync_at: string | null;
  sync_interval_minutes: number;
  imported_count: number;
  created_at: string;
};

/** GET /api/workspaces/:slug/projects/:projectId/plugins/ */
export type TProjectPlugin = TPluginManifest & {
  workspace_enabled: boolean;
  link: TProjectPluginLink | null;
};

/** GET .../plugins/:pluginId/ (project) */
export type TProjectPluginDetail = TPluginManifest & { link: TProjectPluginLink | null };

export type TPluginSyncRunStatus = "running" | "success" | "partial" | "error" | "skipped";

export type TPluginSyncRun = {
  id: string;
  trigger: "scheduled" | "manual";
  status: TPluginSyncRunStatus;
  started_at: string;
  finished_at: string | null;
  created_count: number;
  updated_count: number;
  skipped_count: number;
  failed_count: number;
  errors: { external_id: string | null; message: string }[];
  warnings: string[];
  details: Record<string, number>;
  has_more: boolean;
};

export type TPluginSyncRunPage = {
  results: TPluginSyncRun[];
  total: number;
  page: number;
  per_page: number;
};

/** An external status, for the status mapping (GET .../plugins/:pluginId/statuses/). */
export type TPluginExternalStatus = {
  id: string;
  name: string;
  category: string;
};

export type TPluginTestResult = { ok: boolean; message?: string; error?: string; field?: string };

/** `external_source` of a work item imported by a plugin. */
export type TIssueExternalSource = {
  plugin: string;
  plugin_name: string;
  key: string;
  url: string | null;
};
