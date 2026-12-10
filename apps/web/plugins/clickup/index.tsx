/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// local imports
import type { TPluginUI } from "../types";
import { ClickUpLogo } from "./logo";

/**
 * The ClickUp importer: only its icon. Its forms are generic (the Space → List selects use `depends_on`) and its
 * texts, including where to find the API token, come from the field hints (`plugin_catalog.clickup.*`).
 */
export const CLICKUP_PLUGIN_UI: TPluginUI = {
  icon: ClickUpLogo,
};
