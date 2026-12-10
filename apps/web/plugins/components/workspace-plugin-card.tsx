/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import Link from "next/link";
import { Badge } from "@makeplane/propel/components/badge";
import type { TWorkspacePlugin } from "@plane/types";
// local imports
import { PluginIcon } from "./plugin-icon";
import { usePluginText } from "./use-plugin-text";

/** A plugin on the workspace integrations page: opens its settings. */
export function WorkspacePluginCard(props: { plugin: TWorkspacePlugin; href: string }) {
  const { plugin, href } = props;
  const text = usePluginText(plugin.id);
  const status = plugin.is_enabled
    ? { variant: "success" as const, label: text.t("plugins.workspace.enabled") }
    : plugin.is_configured
      ? { variant: "neutral" as const, label: text.t("plugins.workspace.disabled") }
      : { variant: "warning" as const, label: text.t("plugins.workspace.not_configured") };
  return (
    <Link
      href={href}
      className="flex items-start gap-3 rounded-lg border border-subtle bg-layer-2 px-4 py-3 transition-colors hover:bg-layer-2-hover"
    >
      <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-layer-1">
        <PluginIcon pluginId={plugin.id} />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-body-sm-medium text-primary">{text.name(plugin)}</span>
          <Badge size="sm" variant={status.variant} label={status.label} />
        </div>
        <span className="line-clamp-2 text-caption-md-regular text-tertiary">{text.description(plugin)}</span>
      </div>
    </Link>
  );
}
