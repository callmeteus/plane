/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// plugins
import { WorkspacePluginCard } from "@/plugins/components/workspace-plugin-card";
import { workspacePluginsKey } from "@/plugins/components/workspace-plugin-settings";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import type { Route } from "./+types/page";
import { IntegrationsWorkspaceSettingsHeader } from "./header";

/** The plugins an instance admin enabled; each card opens its workspace settings. */
function WorkspaceIntegrationsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const title = t("workspace_settings.settings.integrations.title");
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined;

  const { data, isLoading } = useSWR(
    isAdmin ? workspacePluginsKey(workspaceSlug) : null,
    () => pluginService.listWorkspacePlugins(workspaceSlug),
    { revalidateOnFocus: false }
  );

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<IntegrationsWorkspaceSettingsHeader workspaceSlug={workspaceSlug} />}>
      <PageHead title={pageTitle} />
      <div className="flex w-full flex-col gap-4">
        <SettingsHeading title={title} description={t("workspace_settings.settings.integrations.description")} />
        {isLoading || !data ? (
          <Loader className="space-y-2">
            <Loader.Item height="72px" />
            <Loader.Item height="72px" />
          </Loader>
        ) : data.length === 0 ? (
          <EmptyStateCompact
            assetKey="project"
            title={t("plugins.workspace.empty_title")}
            description={t("plugins.workspace.empty_description")}
            align="center"
            rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
          />
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {data.map((plugin) => (
              <WorkspacePluginCard
                key={plugin.id}
                plugin={plugin}
                href={`/${workspaceSlug}/settings/integrations/${plugin.id}/`}
              />
            ))}
          </div>
        )}
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(WorkspaceIntegrationsPage);
