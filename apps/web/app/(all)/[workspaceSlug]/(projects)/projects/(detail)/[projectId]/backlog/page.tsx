/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { EIssuesStoreType, EUserProjectRoles } from "@plane/types";
// components
import { PageHead } from "@/components/core/page-title";
import { ProjectLayoutRoot } from "@/components/issues/issue-layouts/roots/project-layout-root";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import type { Route } from "./+types/page";

function ProjectBacklogPage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId } = params;
  // router
  const router = useAppRouter();
  // i18n
  const { t } = useTranslation();
  // store
  const { getProjectById } = useProject();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const project = getProjectById(projectId);
  const pageTitle = project?.name ? `${project?.name} - ${t("sidebar.backlog")}` : undefined;
  const canManageFeatures = allowPermissions([EUserProjectRoles.ADMIN], EUserPermissionsLevel.PROJECT);

  // the backlog view is off: the backlog stays in the work items list
  if (project?.backlog_view === false)
    return (
      <div className="flex h-full w-full items-center justify-center">
        <EmptyStateDetailed
          assetKey="work-item"
          title={t("disabled_project.empty_state.backlog.title")}
          description={t("disabled_project.empty_state.backlog.description")}
          actions={[
            {
              label: t("disabled_project.empty_state.backlog.primary_button.text"),
              onClick: () => router.push(`/${workspaceSlug}/settings/projects/${projectId}/features/backlog`),
              disabled: !canManageFeatures,
              variant: "primary",
            },
          ]}
        />
      </div>
    );

  return (
    <>
      <PageHead title={pageTitle} />
      <div className="h-full w-full">
        <ProjectLayoutRoot storeType={EIssuesStoreType.BACKLOG} />
      </div>
    </>
  );
}

export default observer(ProjectBacklogPage);
