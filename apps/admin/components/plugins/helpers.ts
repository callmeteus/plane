/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { WEB_BASE_URL } from "@plane/constants";
import type { TPluginLinkStatus, TPluginSettingsValues } from "@plane/types";

/** SWR keys of the plugin pages. */
export const PLUGINS_KEY = "INSTANCE_PLUGINS";
export const pluginKey = (pluginId: string) => ["INSTANCE_PLUGIN", pluginId] as const;
export const pluginWorkspacesKey = (pluginId: string) => ["INSTANCE_PLUGIN_WORKSPACES", pluginId] as const;

/** The God Mode page of a plugin. */
export const pluginHref = (pluginId: string) => `/plugins/${encodeURIComponent(pluginId)}`;

export const CAPABILITY_LABELS: Record<string, string> = {
  importer: "Importer",
};

export const capabilityLabel = (capability: string) => CAPABILITY_LABELS[capability] ?? capability;

/** Masked value of a saved secret (see `plane/plugins/config.py`). */
export const SECRET_MASK = "••••••••";

export const LINK_STATUS_LABELS: Record<TPluginLinkStatus, string> = {
  idle: "Idle",
  syncing: "Syncing",
  success: "Success",
  partial: "Partial",
  error: "Error",
};

export const LINK_STATUS_VARIANTS: Record<TPluginLinkStatus, "neutral" | "info" | "success" | "warning" | "danger"> = {
  idle: "neutral",
  syncing: "info",
  success: "success",
  partial: "warning",
  error: "danger",
};

const webBaseURL = (): string => {
  const base = WEB_BASE_URL || (typeof window !== "undefined" ? window.location.origin : "");
  return base.replace(/\/+$/, "");
};

/** The workspace's settings page of the plugin, in the web app. */
export const workspacePluginSettingsURL = (workspaceSlug: string, pluginId: string): string =>
  `${webBaseURL()}/${encodeURIComponent(workspaceSlug)}/settings/integrations/${encodeURIComponent(pluginId)}`;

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

/** The values that differ from the saved ones (a PATCH only sends those; missing keys keep their value). */
export const changedValues = (
  values: TPluginSettingsValues,
  saved: TPluginSettingsValues
): TPluginSettingsValues | null => {
  const changed: TPluginSettingsValues = {};
  for (const [key, value] of Object.entries(values)) {
    if (value !== saved[key]) changed[key] = value;
  }
  return Object.keys(changed).length ? changed : null;
};
