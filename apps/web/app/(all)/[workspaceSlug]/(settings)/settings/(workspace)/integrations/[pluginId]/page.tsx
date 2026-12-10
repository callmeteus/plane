/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// plugins
import { usePluginText } from "@/plugins/components/use-plugin-text";
import { WorkspacePluginSettings, workspacePluginKey } from "@/plugins/components/workspace-plugin-settings";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { IntegrationsWorkspaceSettingsHeader } from "../header";
import type { Route } from "./+types/page";

/** One plugin's workspace settings. */
function WorkspacePluginSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, pluginId } = params;
  const { t } = useTranslation();
  const text = usePluginText(pluginId);
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  const { data, error } = useSWR(
    isAdmin ? workspacePluginKey(workspaceSlug, pluginId) : null,
    () => pluginService.getWorkspacePlugin(workspaceSlug, pluginId),
    { revalidateOnFocus: false }
  );
  const pluginName = data ? text.name(data) : undefined;
  const pageTitle =
    currentWorkspace?.name && pluginName ? `${currentWorkspace.name} - ${pluginName}` : currentWorkspace?.name;

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper
      header={<IntegrationsWorkspaceSettingsHeader workspaceSlug={workspaceSlug} pluginName={pluginName ?? pluginId} />}
    >
      <PageHead title={pageTitle} />
      {error ? (
        <p className="text-body-xs-regular text-tertiary">{t("plugins.workspace.not_found")}</p>
      ) : !data ? (
        <Loader className="space-y-2">
          <Loader.Item height="72px" />
          <Loader.Item height="200px" />
        </Loader>
      ) : (
        <WorkspacePluginSettings workspaceSlug={workspaceSlug} plugin={data} />
      )}
    </SettingsContentWrapper>
  );
}

export default observer(WorkspacePluginSettingsPage);
