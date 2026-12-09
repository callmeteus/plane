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
// hooks
import { useWorkspaceGitHub } from "@/hooks/store/use-workspace-github";

type Props = {
  workspaceSlug: string;
  account: string | undefined;
  isOpen: boolean;
  onClose: () => void;
};

export const DisconnectGitHubModal = observer(function DisconnectGitHubModal(props: Props) {
  const { workspaceSlug, account, isOpen, onClose } = props;
  // states
  const [isSubmitting, setIsSubmitting] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { disconnect } = useWorkspaceGitHub();

  const handleDisconnect = async () => {
    setIsSubmitting(true);
    try {
      await disconnect(workspaceSlug);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.github.toasts.disconnected"),
      });
      onClose();
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ConfirmDialog
      isOpen={isOpen}
      handleClose={onClose}
      handleSubmit={handleDisconnect}
      isSubmitting={isSubmitting}
      title={t("workspace_settings.settings.github.disconnect_modal.title")}
      content={t("workspace_settings.settings.github.disconnect_modal.content", { account: account ?? "" })}
    />
  );
});
