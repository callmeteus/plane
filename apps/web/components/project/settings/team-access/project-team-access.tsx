/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { CloseOutline } from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { ROLE, EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import type { EUserProjectRoles, TTeamProjectAccess } from "@plane/types";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
// hooks
import { useTeam } from "@/hooks/store/use-team";
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AddTeamAccessModal } from "./add-team-access-modal";
import { TeamRoleSelect } from "./role-select";

type Props = {
  workspaceSlug: string;
  projectId: string;
};

/** Teams with a role on the project. Project admins grant, change and remove team access here. */
export const ProjectTeamAccess = observer(function ProjectTeamAccess(props: Props) {
  const { workspaceSlug, projectId } = props;
  // states
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);
  const [accessToRemove, setAccessToRemove] = useState<TTeamProjectAccess | undefined>(undefined);
  const [isRemoving, setIsRemoving] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { allowPermissions } = useUserPermissions();
  const {
    projectTeamAccesses,
    fetchProjectTeamAccesses,
    fetchTeams,
    getWorkspaceTeams,
    getTeamById,
    updateProjectTeamAccess,
    revokeProjectTeamAccess,
  } = useTeam();
  // derived values
  const isProjectAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT);
  const canListTeams = allowPermissions(
    [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
    EUserPermissionsLevel.WORKSPACE
  );
  const accesses = projectTeamAccesses[projectId];
  const grantedTeamIds = new Set((accesses ?? []).map((access) => access.team));
  const availableTeams = (getWorkspaceTeams(workspaceSlug) ?? []).filter((team) => !grantedTeamIds.has(team.id));

  useSWR(`PROJECT_TEAM_ACCESSES_${projectId}`, () => fetchProjectTeamAccesses(workspaceSlug, projectId), {
    revalidateOnFocus: false,
  });
  useSWR(canListTeams ? `WORKSPACE_TEAMS_${workspaceSlug}` : null, () => fetchTeams(workspaceSlug), {
    revalidateOnFocus: false,
  });

  const showError = (error: unknown) =>
    setToast({
      type: "error",
      title: t("workspace_settings.settings.teams.toasts.error_title"),
      message: (error as { error?: string } | undefined)?.error ?? t("workspace_settings.settings.teams.toasts.error"),
    });

  const handleRoleChange = async (access: TTeamProjectAccess, role: EUserProjectRoles) => {
    if (role === access.role) return;
    try {
      await updateProjectTeamAccess(workspaceSlug, projectId, access.id, role);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("project_settings.members.teams.toasts.updated"),
      });
    } catch (error) {
      showError(error);
    }
  };

  const handleRemove = async () => {
    if (!accessToRemove) return;
    setIsRemoving(true);
    try {
      await revokeProjectTeamAccess(workspaceSlug, projectId, accessToRemove.id);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("project_settings.members.teams.toasts.removed"),
      });
      setAccessToRemove(undefined);
    } catch (error) {
      showError(error);
    } finally {
      setIsRemoving(false);
    }
  };

  // members and guests without team access don't need an empty section
  if (!isProjectAdmin && !accesses?.length) return null;

  return (
    <section className="mb-6">
      <AddTeamAccessModal
        workspaceSlug={workspaceSlug}
        projectId={projectId}
        isOpen={isAddModalOpen}
        onClose={() => setIsAddModalOpen(false)}
        availableTeams={availableTeams}
      />
      <ConfirmDialog
        isOpen={!!accessToRemove}
        handleClose={() => setAccessToRemove(undefined)}
        handleSubmit={handleRemove}
        isSubmitting={isRemoving}
        primaryButtonText={{ default: t("remove"), loading: t("removing") }}
        title={t("project_settings.members.teams.remove.title")}
        content={t("project_settings.members.teams.remove.content", { name: accessToRemove?.team_name ?? "" })}
      />
      <div className="flex items-center justify-between gap-4 pt-1 pb-3">
        <div className="flex flex-col gap-0.5">
          <div className="text-body-md-semibold">{t("project_settings.members.teams.title")}</div>
          <div className="text-body-xs-regular text-tertiary">
            {t("project_settings.members.teams.description")}{" "}
            {canListTeams && (
              <Link href={`/${workspaceSlug}/settings/teams`} className="text-accent-primary hover:underline">
                {t("project_settings.members.teams.manage_teams")}
              </Link>
            )}
          </div>
        </div>
        {isProjectAdmin && (
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            label={t("project_settings.members.teams.add_team")}
            onClick={() => setIsAddModalOpen(true)}
          />
        )}
      </div>
      {accesses && accesses.length > 0 ? (
        <div className="divide-y divide-subtle rounded-lg border border-subtle">
          {accesses.map((access) => {
            const memberIds = getTeamById(access.team)?.member_ids ?? [];
            return (
              <div key={access.id} className="flex items-center gap-3 px-3 py-2">
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <span className="truncate text-body-sm-medium text-primary">{access.team_name}</span>
                  {memberIds.length > 0 && (
                    <div className="flex items-center gap-1.5">
                      <ButtonAvatars showTooltip userIds={memberIds} max={4} />
                      <span className="text-caption-md-regular text-tertiary">
                        {t("workspace_settings.settings.teams.members_count", { count: memberIds.length })}
                      </span>
                    </div>
                  )}
                </div>
                <div className="w-32 shrink-0">
                  {isProjectAdmin ? (
                    <TeamRoleSelect value={access.role} onChange={(role) => void handleRoleChange(access, role)} />
                  ) : (
                    <span className="text-body-xs-regular text-secondary">{t(ROLE[access.role])}</span>
                  )}
                </div>
                {isProjectAdmin && (
                  <Tooltip label={t("project_settings.members.teams.remove.title")}>
                    <IconButton
                      variant="ghost"
                      size="sm"
                      aria-label={t("project_settings.members.teams.remove.title")}
                      icon={<Icon icon={CloseOutline} />}
                      onClick={() => setAccessToRemove(access)}
                    />
                  </Tooltip>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-subtle px-3 py-4 text-center text-body-xs-regular text-tertiary">
          {t("project_settings.members.teams.empty")}
        </div>
      )}
    </section>
  );
});
