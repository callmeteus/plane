/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { WorkspacePermissionRow } from "@/components/workspace/settings/permissions";
// hooks
import { useTeam } from "@/hooks/store/use-team";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useWorkspacePermission } from "@/hooks/store/use-workspace-permission";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { PermissionsWorkspaceSettingsHeader } from "./header";

const WorkspacePermissionsSettingsPage = observer(function WorkspacePermissionsSettingsPage({
  params,
}: Route.ComponentProps) {
  const { workspaceSlug } = params;
  // store hooks
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { settings, fetchSettings } = useWorkspacePermission();
  const { fetchTeams, getWorkspaceTeams } = useTeam();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const workspaceSettings = settings[workspaceSlug];
  const teams = getWorkspaceTeams(workspaceSlug) ?? [];
  const pageTitle = currentWorkspace?.name
    ? `${currentWorkspace.name} - ${t("workspace_settings.settings.permissions.title")}`
    : undefined;

  useSWR(isAdmin ? `WORKSPACE_PERMISSION_SETTINGS_${workspaceSlug}` : null, () => fetchSettings(workspaceSlug), {
    revalidateOnFocus: false,
  });
  useSWR(isAdmin ? `WORKSPACE_TEAMS_${workspaceSlug}` : null, () => fetchTeams(workspaceSlug), {
    revalidateOnFocus: false,
  });

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<PermissionsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <div className="w-full">
        <SettingsHeading
          title={t("workspace_settings.settings.permissions.title")}
          description={t("workspace_settings.settings.permissions.description")}
        />
        {!workspaceSettings ? (
          <Loader className="mt-4 space-y-2">
            <Loader.Item height="64px" />
            <Loader.Item height="64px" />
            <Loader.Item height="64px" />
            <Loader.Item height="64px" />
          </Loader>
        ) : (
          <>
            <div className="mt-4 divide-y divide-subtle rounded-lg border border-subtle">
              {workspaceSettings.map((setting) => (
                <WorkspacePermissionRow
                  key={setting.key}
                  workspaceSlug={workspaceSlug}
                  setting={setting}
                  teams={teams}
                />
              ))}
            </div>
            {teams.length === 0 && (
              <p className="mt-3 text-body-xs-regular text-tertiary">
                {t("workspace_settings.settings.permissions.no_teams")}{" "}
                <Link href={`/${workspaceSlug}/settings/teams`} className="text-accent-primary hover:underline">
                  {t("workspace_settings.settings.teams.create_team")}
                </Link>
              </p>
            )}
          </>
        )}
      </div>
    </SettingsContentWrapper>
  );
});

export default WorkspacePermissionsSettingsPage;
