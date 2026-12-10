/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// local imports
import type { TPluginUI } from "../types";
import { JiraConnectionHelp } from "./connection-help";
import { JiraLogo } from "./logo";

/** Jira importer: its logo and the steps to connect a site; the forms are the generic ones. */
export const JIRA_PLUGIN_UI: TPluginUI = {
  icon: JiraLogo,
  WorkspaceSettingsExtra: JiraConnectionHelp,
};
