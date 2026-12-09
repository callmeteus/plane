/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { AutomationRulesSection } from "@/components/automation/rules";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { AutomationsWorkspaceSettingsHeader } from "./header";

/** Workspace settings → Automations: rules that run across the workspace's projects. */
function WorkspaceAutomationsSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const title = t("automations.global_automations.settings.title");
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined;

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<AutomationsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <div className="flex w-full flex-col gap-6">
        <SettingsHeading title={title} description={t("automations.global_automations.settings.description")} />
        <AutomationRulesSection
          scopeRef={{ workspaceSlug }}
          basePath={`/${workspaceSlug}/settings/automations`}
          canEdit={isAdmin}
        />
      </div>
    </SettingsContentWrapper>
  );
}

export default observer(WorkspaceAutomationsSettingsPage);
