/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TPluginUI } from "./types";
// plugins
import { CLICKUP_PLUGIN_UI } from "./clickup";
import { EXAMPLE_PLUGIN_UI } from "./example";
import { JIRA_PLUGIN_UI } from "./jira";

/**
 * Plugin id (the backend `Plugin.id`) → its optional web extras. Static imports, so a plugin's UI is part of the
 * build. A plugin missing here still works: generic icon and forms rendered from its schema.
 */
export const PLUGIN_UI_REGISTRY: Record<string, TPluginUI> = {
  clickup: CLICKUP_PLUGIN_UI,
  example: EXAMPLE_PLUGIN_UI,
  jira: JIRA_PLUGIN_UI,
};

const EMPTY: TPluginUI = {};

export const getPluginUI = (pluginId: string): TPluginUI => PLUGIN_UI_REGISTRY[pluginId] ?? EMPTY;
