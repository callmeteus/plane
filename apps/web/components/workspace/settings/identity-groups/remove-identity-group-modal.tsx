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
import type { TWorkspaceIdentityGroup } from "@plane/types";
// hooks
import { useWorkspaceIdentityGroup } from "@/hooks/store/use-workspace-identity-group";

type Props = {
  workspaceSlug: string;
  group: TWorkspaceIdentityGroup | undefined;
  onClose: () => void;
};

export const RemoveIdentityGroupModal = observer(function RemoveIdentityGroupModal(props: Props) {
  const { workspaceSlug, group, onClose } = props;
  // states
  const [isRemoving, setIsRemoving] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { deleteGroup } = useWorkspaceIdentityGroup();

  const handleRemove = async () => {
    if (!group) return;
    setIsRemoving(true);
    try {
      await deleteGroup(workspaceSlug, group.id);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.identity_groups.toasts.removed"),
      });
      onClose();
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    } finally {
      setIsRemoving(false);
    }
  };

  return (
    <ConfirmDialog
      isOpen={!!group}
      handleClose={onClose}
      handleSubmit={handleRemove}
      isSubmitting={isRemoving}
      title={t("workspace_settings.settings.identity_groups.delete.title")}
      content={t("workspace_settings.settings.identity_groups.delete.content", { name: group?.group_name ?? "" })}
    />
  );
});
