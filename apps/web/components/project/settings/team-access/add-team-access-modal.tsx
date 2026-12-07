/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Select } from "@plane/blocks/select";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { EUserProjectRoles } from "@plane/types";
import type { TTeam } from "@plane/types";
// hooks
import { useTeam } from "@/hooks/store/use-team";
// local imports
import { TeamRoleSelect } from "./role-select";

type Props = {
  workspaceSlug: string;
  projectId: string;
  isOpen: boolean;
  onClose: () => void;
  /** Teams that don't have access to the project yet. */
  availableTeams: TTeam[];
};

export const AddTeamAccessModal = observer(function AddTeamAccessModal(props: Props) {
  const { workspaceSlug, projectId, isOpen, onClose, availableTeams } = props;
  // states
  const [team, setTeam] = useState<TTeam | null>(null);
  const [role, setRole] = useState<EUserProjectRoles>(EUserProjectRoles.MEMBER);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { grantProjectTeamAccess } = useTeam();

  useEffect(() => {
    if (!isOpen) return;
    setTeam(null);
    setRole(EUserProjectRoles.MEMBER);
  }, [isOpen]);

  const handleSubmit = async () => {
    if (!team) return;
    setIsSubmitting(true);
    try {
      await grantProjectTeamAccess(workspaceSlug, projectId, team.id, role);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("project_settings.members.teams.toasts.added"),
      });
      onClose();
    } catch (error) {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message:
          (error as { error?: string } | undefined)?.error ?? t("workspace_settings.settings.teams.toasts.error"),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="sm">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>{t("project_settings.members.teams.add_team")}</DialogTitle>
              <DialogDescription>{t("project_settings.members.teams.modal_description")}</DialogDescription>
            </DialogHeading>
          </DialogHeader>
          <DialogBody>
            <div className="flex items-center gap-2">
              <div className="min-w-0 flex-1">
                <Select<TTeam>
                  getValues={() => availableTeams}
                  value={team}
                  onChange={(teamId) => setTeam(availableTeams.find((option) => option.id === teamId) ?? null)}
                  getOptionValue={(option) => option.id}
                  getOptionLabel={(option) => option.name}
                  placeholder={t("project_settings.members.teams.select_team")}
                  pinSelected={false}
                >
                  <Select.Trigger<TTeam> variant="select-md">
                    <span className="min-w-0 grow truncate text-left">
                      {team?.name ?? t("project_settings.members.teams.select_team")}
                    </span>
                  </Select.Trigger>
                </Select>
              </div>
              <div className="w-32 shrink-0">
                <TeamRoleSelect value={role} onChange={setRole} />
              </div>
            </div>
            {availableTeams.length === 0 && (
              <p className="mt-3 text-caption-md-regular text-tertiary">
                {t("project_settings.members.teams.no_teams_available")}
              </p>
            )}
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button variant="secondary" size="md" stretch="auto" onClick={onClose} label={t("cancel")} />
          <Button
            variant="primary"
            size="md"
            stretch="auto"
            disabled={!team}
            loading={isSubmitting}
            onClick={() => void handleSubmit()}
            label={t("project_settings.members.teams.add_team")}
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
});
