/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Button } from "@makeplane/propel/components/button";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TTeam } from "@plane/types";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { DeleteTeamModal, TeamFormModal, TeamsList } from "@/components/workspace/settings/teams";
// hooks
import { useTeam } from "@/hooks/store/use-team";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useUser, useUserPermissions } from "@/hooks/store/user";
// local imports
import type { Route } from "./+types/page";
import { TeamsWorkspaceSettingsHeader } from "./header";

const WorkspaceTeamsSettingsPage = observer(function WorkspaceTeamsSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  // states
  const [formTeam, setFormTeam] = useState<TTeam | "new" | undefined>(undefined);
  const [teamToDelete, setTeamToDelete] = useState<TTeam | undefined>(undefined);
  // store hooks
  const { t } = useTranslation();
  const { data: currentUser } = useUser();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { fetchTeams, getWorkspaceTeams } = useTeam();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const canView = allowPermissions([EUserPermissions.ADMIN, EUserPermissions.MEMBER], EUserPermissionsLevel.WORKSPACE);
  const teams = getWorkspaceTeams(workspaceSlug);
  const pageTitle = currentWorkspace?.name
    ? `${currentWorkspace.name} - ${t("workspace_settings.settings.teams.title")}`
    : undefined;
  const canEdit = (team: TTeam) => isAdmin || (!!currentUser?.id && team.lead_ids.includes(currentUser.id));

  useSWR(canView ? `WORKSPACE_TEAMS_${workspaceSlug}` : null, () => fetchTeams(workspaceSlug), {
    revalidateOnFocus: false,
  });

  if (workspaceUserInfo && !canView) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<TeamsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <TeamFormModal
        workspaceSlug={workspaceSlug}
        isOpen={!!formTeam}
        team={formTeam === "new" ? undefined : formTeam}
        onClose={() => setFormTeam(undefined)}
      />
      <DeleteTeamModal workspaceSlug={workspaceSlug} team={teamToDelete} onClose={() => setTeamToDelete(undefined)} />
      <div className="w-full">
        <SettingsHeading
          title={t("workspace_settings.settings.teams.title")}
          description={t("workspace_settings.settings.teams.description")}
          control={
            isAdmin && (
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("workspace_settings.settings.teams.create_team")}
                onClick={() => setFormTeam("new")}
              />
            )
          }
        />
        {!teams ? (
          <Loader className="mt-4 space-y-2">
            <Loader.Item height="48px" />
            <Loader.Item height="48px" />
            <Loader.Item height="48px" />
          </Loader>
        ) : teams.length > 0 ? (
          <div className="mt-4">
            <TeamsList
              teams={teams}
              canEdit={canEdit}
              canDelete={isAdmin}
              onEdit={(team) => setFormTeam(team)}
              onDelete={(team) => setTeamToDelete(team)}
            />
          </div>
        ) : (
          <div className="mt-4">
            <EmptyStateCompact
              assetKey="members"
              title={t("workspace_settings.settings.teams.empty.title")}
              description={t(
                isAdmin
                  ? "workspace_settings.settings.teams.empty.description"
                  : "workspace_settings.settings.teams.empty.admin_only"
              )}
              actions={
                isAdmin
                  ? [{ label: t("workspace_settings.settings.teams.create_team"), onClick: () => setFormTeam("new") }]
                  : []
              }
              align="center"
              rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
            />
          </div>
        )}
      </div>
    </SettingsContentWrapper>
  );
});

export default WorkspaceTeamsSettingsPage;
