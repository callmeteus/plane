/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { IntegrationsOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
// local imports
import { getPluginUI } from "../registry";

/** The plugin's icon from the web registry, or a generic one. */
export function PluginIcon(props: { pluginId: string; className?: string }) {
  const { pluginId, className } = props;
  const Icon = getPluginUI(pluginId).icon ?? IntegrationsOutline;
  return <Icon className={cn("size-5 text-secondary", className)} />;
}
