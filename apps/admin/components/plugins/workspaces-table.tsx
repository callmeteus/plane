/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import useSWR from "swr";
// plane internal packages
import { Badge } from "@makeplane/propel/components/badge";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { NewTabOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { InstanceService } from "@plane/services";
import type { TInstancePluginWorkspace } from "@plane/types";
import { calculateTimeAgo, cn, renderFormattedDate } from "@plane/utils";
// local imports
import { LINK_STATUS_LABELS, LINK_STATUS_VARIANTS, pluginWorkspacesKey, workspacePluginSettingsURL } from "./helpers";

const instanceService = new InstanceService();

function YesNo(props: { value: boolean; yes: string; no: string }) {
  const { value, yes, no } = props;
  return <Badge size="sm" variant={value ? "success" : "neutral"} label={value ? yes : no} />;
}

function TimeAgo(props: { value: string }) {
  const { value } = props;
  return (
    <Tooltip label={`${renderFormattedDate(value)} ${new Date(value).toLocaleTimeString()}`}>
      <time dateTime={value} className="text-caption-md-regular text-tertiary">
        {calculateTimeAgo(value)}
      </time>
    </Tooltip>
  );
}

function LastTest(props: { workspace: TInstancePluginWorkspace }) {
  const { last_test: lastTest } = props.workspace;
  if (!lastTest) return <span className="text-caption-md-regular text-tertiary">Never</span>;
  return (
    <div className="flex flex-col items-start gap-1">
      <Tooltip label={lastTest.message || (lastTest.ok ? "Connected" : "Failed")}>
        <span>
          <Badge size="sm" variant={lastTest.ok ? "success" : "danger"} label={lastTest.ok ? "Passed" : "Failed"} />
        </span>
      </Tooltip>
      <TimeAgo value={lastTest.tested_at} />
    </div>
  );
}

function LastSync(props: { workspace: TInstancePluginWorkspace }) {
  const { last_sync_at: lastSyncAt, last_sync_status: status } = props.workspace;
  if (!lastSyncAt) return <span className="text-caption-md-regular text-tertiary">Never</span>;
  return (
    <div className="flex flex-col items-start gap-1">
      {status && <Badge size="sm" variant={LINK_STATUS_VARIANTS[status]} label={LINK_STATUS_LABELS[status]} />}
      <TimeAgo value={lastSyncAt} />
    </div>
  );
}

const COLUMNS = ["Workspace", "Enabled", "Configured", "Last test", "Linked projects", "Last sync", "Errors (24h)"];

type Props = {
  pluginId: string;
  pluginName: string;
};

/** Every workspace and its use of the plugin, with a link to the workspace's plugin settings in the web app. */
export function PluginWorkspacesTable(props: Props) {
  const { pluginId, pluginName } = props;
  const { data, error, isLoading } = useSWR(pluginWorkspacesKey(pluginId), () =>
    instanceService.pluginWorkspaces(pluginId)
  );

  if (isLoading || (!data && !error))
    return (
      <Loader className="space-y-2">
        <Loader.Item height="40px" />
        <Loader.Item height="40px" />
        <Loader.Item height="40px" />
      </Loader>
    );
  if (error) return <p className="text-body-xs-regular text-danger-primary">Could not load the workspaces.</p>;
  if (!data?.length) return <p className="text-body-xs-regular text-tertiary">There are no workspaces yet.</p>;

  return (
    <div className="overflow-x-auto rounded-lg border border-subtle">
      <table className="w-full min-w-[880px] text-left">
        <caption className="sr-only">Workspaces using {pluginName}</caption>
        <thead className="border-b border-subtle bg-layer-2">
          <tr>
            {COLUMNS.map((column) => (
              <th key={column} scope="col" className="px-3 py-2 text-caption-md-medium whitespace-nowrap text-tertiary">
                {column}
              </th>
            ))}
            <th scope="col" className="px-3 py-2">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {data.map((workspace) => (
            <tr key={workspace.id} className="border-b border-subtle align-top last:border-b-0">
              <th scope="row" className="font-normal px-3 py-2.5">
                <div className="flex min-w-0 flex-col">
                  <span className="truncate text-body-xs-medium text-primary" title={workspace.name}>
                    {workspace.name}
                  </span>
                  <span className="truncate text-caption-md-regular text-tertiary" title={workspace.slug}>
                    {workspace.slug}
                  </span>
                </div>
              </th>
              <td className="px-3 py-2.5">
                <YesNo value={workspace.is_enabled} yes="On" no="Off" />
              </td>
              <td className="px-3 py-2.5">
                <YesNo value={workspace.is_configured} yes="Yes" no="No" />
              </td>
              <td className="px-3 py-2.5">
                <LastTest workspace={workspace} />
              </td>
              <td className="px-3 py-2.5 text-body-xs-regular text-primary">{workspace.linked_projects}</td>
              <td className="px-3 py-2.5">
                <LastSync workspace={workspace} />
              </td>
              <td
                className={cn("px-3 py-2.5 text-body-xs-regular", {
                  "text-danger-primary": workspace.errors_24h > 0,
                  "text-primary": workspace.errors_24h === 0,
                })}
              >
                {workspace.errors_24h}
              </td>
              <td className="px-3 py-2.5 text-right">
                <a
                  href={workspacePluginSettingsURL(workspace.slug, pluginId)}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-sm text-body-xs-medium whitespace-nowrap text-accent-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-strong focus-visible:outline-solid"
                  aria-label={`Open ${pluginName} settings of ${workspace.name} (new tab)`}
                >
                  Open
                  <NewTabOutline className="size-3.5" />
                </a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
