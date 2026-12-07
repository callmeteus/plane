/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TTeam } from "@plane/types";
// hooks
import { useTeam } from "@/hooks/store/use-team";

type Props = {
  workspaceSlug: string;
  team: TTeam | undefined;
  onClose: () => void;
};

export const DeleteTeamModal = observer(function DeleteTeamModal(props: Props) {
  const { workspaceSlug, team, onClose } = props;
  // states
  const [isDeleting, setIsDeleting] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { deleteTeam } = useTeam();

  const handleDelete = async () => {
    if (!team) return;
    setIsDeleting(true);
    try {
      await deleteTeam(workspaceSlug, team.id);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.teams.toasts.deleted"),
      });
      onClose();
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <ConfirmDialog
      isOpen={!!team}
      handleClose={onClose}
      handleSubmit={handleDelete}
      isSubmitting={isDeleting}
      title={t("workspace_settings.settings.teams.delete.title")}
      content={t("workspace_settings.settings.teams.delete.content", { name: team?.name ?? "" })}
    />
  );
});
