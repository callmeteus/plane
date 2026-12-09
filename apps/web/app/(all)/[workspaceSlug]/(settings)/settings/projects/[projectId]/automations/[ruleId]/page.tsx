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
import { AutomationRuleEditor } from "@/components/automation/rules";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
// hooks
import { useProject } from "@/hooks/store/use-project";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AutomationsProjectSettingsHeader } from "../header";
import type { Route } from "./+types/page";

function ProjectAutomationRulePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, projectId, ruleId } = params;
  const { t } = useTranslation();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { currentProjectDetails } = useProject();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT);
  const title = t("automation_rules.editor.edit_title");
  const pageTitle = currentProjectDetails?.name ? `${currentProjectDetails.name} - ${title}` : undefined;

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" isProjectView className="h-auto" />;

  return (
    <SettingsContentWrapper header={<AutomationsProjectSettingsHeader />}>
      <PageHead title={pageTitle} />
      <AutomationRuleEditor
        key={ruleId}
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        ruleId={ruleId}
        basePath={`/${workspaceSlug}/settings/projects/${projectId}/automations`}
      />
    </SettingsContentWrapper>
  );
}

export default observer(ProjectAutomationRulePage);
