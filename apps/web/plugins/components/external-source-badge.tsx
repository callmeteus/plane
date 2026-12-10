/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { NewTabOutline } from "@makeplane/propel/icons";
import type { TIssueExternalSource } from "@plane/types";
// local imports
import { PluginIcon } from "./plugin-icon";
import { usePluginText } from "./use-plugin-text";

/** "Imported from <plugin>" with the external key, linked to the item in the source. */
export function ExternalSourceBadge(props: { source: TIssueExternalSource }) {
  const { source } = props;
  const text = usePluginText(source.plugin);
  const name = text.name({ name: source.plugin_name });
  const content = (
    <>
      <PluginIcon pluginId={source.plugin} className="size-3.5 shrink-0" />
      <span className="truncate">{text.t("plugins.imported_from", { name })}</span>
      {source.key && <span className="shrink-0 font-medium">{source.key}</span>}
      {source.url && <NewTabOutline className="size-3 shrink-0" />}
    </>
  );
  const className =
    "flex h-8 min-w-0 items-center gap-1.5 rounded-sm px-2 text-body-xs-regular text-secondary hover:bg-layer-transparent-hover";
  return source.url ? (
    <a href={source.url} target="_blank" rel="noopener noreferrer" className={className}>
      {content}
    </a>
  ) : (
    <div className={className}>{content}</div>
  );
}
