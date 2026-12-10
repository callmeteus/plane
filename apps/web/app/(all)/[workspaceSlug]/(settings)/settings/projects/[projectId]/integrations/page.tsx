/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TProjectPlugin } from "@plane/types";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
// plugins
import { PluginIcon } from "@/plugins/components/plugin-icon";
import { projectPluginsKey } from "@/plugins/components/project-plugin-settings";
import { usePluginText } from "@/plugins/components/use-plugin-text";
// services
import { pluginService } from "@/services/plugin.service";
// local imports
import type { Route } from "./+types/page";
import { IntegrationsProjectSettingsHeader } from "./header";

function ProjectPluginRow(props: { workspaceSlug: string; projectId: string; plugin: TProjectPlugin }) {
  const { workspaceSlug, projectId, plugin } = props;
  const text = usePluginText(plugin.id);
  const link = plugin.link;
  const badge = !plugin.workspace_enabled
    ? { variant: "neutral" as const, label: text.t("plugins.project.workspace_disabled") }
    : link
      ? link.is_enabled
        ? { variant: "success" as const, label: text.t("plugins.project.linked_badge") }
        : { variant: "warning" as const, label: text.t("plugins.project.status.paused") }
      : { variant: "neutral" as const, label: text.t("plugins.project.not_linked") };
  return (
    <Link
      href={`/${workspaceSlug}/settings/projects/${projectId}/integrations/${plugin.id}/`}
      className="flex items-start gap-3 rounded-lg border border-subtle bg-layer-2 px-4 py-3 transition-colors hover:bg-layer-2-hover"
    >
      <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-layer-1">
        <PluginIcon pluginId={plugin.id} />
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-body-sm-medium text-primary">{text.name(plugin)}</span>
          <Badge size="sm" variant={badge.variant} label={badge.label} />
        </div>
        <span className="line-clamp-2 text-caption-md-regular text-tertiary">
          {link?.last_error ?? text.description(plugin)}
        </span>
      </div>
    </Link>
  );
}

/** The workspace's plugins and whether this project is linked to each. */
function ProjectIntegrationsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  const { t } = useTranslation();
  const { currentProjectDetails } = useProject();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const canEdit = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const pageTitle = currentProjectDetails?.name
    ? `${currentProjectDetails.name} - ${t("project_settings.integrations.label")}`
    : undefined;

  const { data } = useSWR(
    canEdit ? projectPluginsKey(workspaceSlug, projectId) : null,
    () => pluginService.listProjectPlugins(workspaceSlug, projectId),
    { revalidateOnFocus: false }
  );

  if (workspaceUserInfo && !canEdit) return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;

  return (
    <SettingsContentWrapper
      header={<IntegrationsProjectSettingsHeader workspaceSlug={workspaceSlug} projectId={projectId} />}
    >
      <PageHead title={pageTitle} />
      <div className="flex w-full flex-col gap-4">
        <SettingsHeading
          title={t("project_settings.integrations.heading")}
          description={t("project_settings.integrations.description")}
        />
        {!data ? (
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
          <div className="flex flex-col gap-3">
            {data.map((plugin) => (
              <ProjectPluginRow key={plugin.id} workspaceSlug={workspaceSlug} projectId={projectId} plugin={plugin} />
            ))}
          </div>
        )}
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(ProjectIntegrationsPage);
