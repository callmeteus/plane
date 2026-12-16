/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ComponentType } from "react";
import { AddCubeOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
// local imports
import { ClickUpLogo, JiraLogo } from "./logos";

/**
 * Plugin manifest `icon` (defaults to the plugin id) → its logo in God Mode. Keep in sync with the web registry
 * (apps/web/plugins/registry.ts); plugins missing here get the generic icon.
 */
const PLUGIN_ICONS: Record<string, ComponentType<{ className?: string }>> = {
  clickup: ClickUpLogo,
  jira: JiraLogo,
};

type Props = {
  icon: string;
  className?: string;
};

/** A plugin's logo, or a generic icon. */
export function PluginIcon(props: Props) {
  const { icon, className } = props;
  const Logo = PLUGIN_ICONS[icon] ?? AddCubeOutline;
  return <Logo className={cn("size-5 text-secondary", className)} />;
}

/** A plugin's icon on a tile, as on the other God Mode cards. */
export function PluginIconTile(props: Props & { size?: "md" | "lg" }) {
  const { icon, className, size = "md" } = props;
  return (
    <div
      className={cn("grid shrink-0 place-items-center rounded-lg bg-layer-1", {
        "size-10": size === "md",
        "size-12": size === "lg",
      })}
    >
      <PluginIcon icon={icon} className={cn({ "size-6": size === "lg" }, className)} />
    </div>
  );
}
