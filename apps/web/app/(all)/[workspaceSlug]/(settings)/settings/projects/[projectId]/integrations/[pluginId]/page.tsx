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
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// plugins
import {
  ProjectPluginNotEnabled,
  ProjectPluginSettings,
  projectPluginKey,
  projectPluginsKey,
} from "@/plugins/components/project-plugin-settings";
import { usePluginText } from "@/plugins/components/use-plugin-text";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import { IntegrationsProjectSettingsHeader } from "../header";
import type { Route } from "./+types/page";

/** The project's link to one plugin. */
function ProjectPluginPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, pluginId } = params;
  const { t } = useTranslation();
  const text = usePluginText(pluginId);
  const router = useAppRouter();
  const { currentProjectDetails } = useProject();
  const { fetchProjectStates } = useProjectState();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const canEdit = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);

  // the list says whether the workspace enabled the plugin
  const { data: plugins } = useSWR(
    canEdit ? projectPluginsKey(workspaceSlug, projectId) : null,
    () => pluginService.listProjectPlugins(workspaceSlug, projectId),
    { revalidateOnFocus: false }
  );
  const listed = plugins?.find((plugin) => plugin.id === pluginId);
  const { data, error } = useSWR(
    canEdit ? projectPluginKey(workspaceSlug, projectId, pluginId) : null,
    () => pluginService.getProjectPlugin(workspaceSlug, projectId, pluginId),
    { revalidateOnFocus: false, refreshInterval: (latest) => (latest?.link?.is_syncing ? 5000 : 30000) }
  );
  useSWR(canEdit ? `PROJECT_STATES_${projectId}` : null, () => fetchProjectStates(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });

  const pluginName = data ? text.name(data) : listed ? text.name(listed) : pluginId;
  const pageTitle = currentProjectDetails?.name ? `${currentProjectDetails.name} - ${pluginName}` : undefined;

  if (workspaceUserInfo && !canEdit) return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;

  return (
    <SettingsContentWrapper
      header={
        <IntegrationsProjectSettingsHeader
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          pluginName={pluginName}
        />
      }
    >
      <PageHead title={pageTitle} />
      {error || (plugins && !listed) ? (
        <p className="text-body-xs-regular text-tertiary">{t("plugins.workspace.not_found")}</p>
      ) : !data || !plugins ? (
        <Loader className="space-y-2">
          <Loader.Item height="72px" />
          <Loader.Item height="200px" />
        </Loader>
      ) : !listed?.workspace_enabled ? (
        <ProjectPluginNotEnabled
          workspaceSlug={workspaceSlug}
          pluginName={pluginName}
          isWorkspaceAdmin={isWorkspaceAdmin}
        />
      ) : (
        <ProjectPluginSettings
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          plugin={data}
          canEdit={canEdit}
          onUnlinked={() => router.push(`/${workspaceSlug}/settings/projects/${projectId}/integrations/`)}
        />
      )}
    </SettingsContentWrapper>
  );
}

export default observer(ProjectPluginPage);
