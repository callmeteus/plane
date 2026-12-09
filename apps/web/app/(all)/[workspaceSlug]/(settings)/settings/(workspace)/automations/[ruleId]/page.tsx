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
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AutomationsWorkspaceSettingsHeader } from "../header";
import type { Route } from "./+types/page";

function WorkspaceAutomationRulePage({ params }: Route.ComponentProps) {
  const { workspaceSlug, ruleId } = params;
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const title = t("automation_rules.editor.edit_title");
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined;

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<AutomationsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <AutomationRuleEditor
        key={ruleId}
        workspaceSlug={workspaceSlug}
        ruleId={ruleId}
        basePath={`/${workspaceSlug}/settings/automations`}
      />
    </SettingsContentWrapper>
  );
}

export default observer(WorkspaceAutomationRulePage);
