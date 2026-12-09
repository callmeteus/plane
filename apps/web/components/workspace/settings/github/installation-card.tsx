/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { Github, LockOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TWorkspaceGitHubInstallation } from "@plane/types";
// hooks
import { useWorkspaceGitHub } from "@/hooks/store/use-workspace-github";

type Props = {
  workspaceSlug: string;
  installation: TWorkspaceGitHubInstallation;
  onDisconnect: () => void;
};

/** The connected GitHub account, its repositories and the actions on the installation. */
export const GitHubInstallationCard = observer(function GitHubInstallationCard(props: Props) {
  const { workspaceSlug, installation, onDisconnect } = props;
  // states
  const [isSyncing, setIsSyncing] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { syncInstallation } = useWorkspaceGitHub();
  // derived values
  const accountType =
    installation.account_type === "Organization"
      ? t("workspace_settings.settings.github.account_type.organization")
      : t("workspace_settings.settings.github.account_type.user");
  const selection =
    installation.repository_selection === "all"
      ? t("workspace_settings.settings.github.repositories.all")
      : t("workspace_settings.settings.github.repositories.selected");

  const handleSync = async () => {
    setIsSyncing(true);
    try {
      await syncInstallation(workspaceSlug);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.github.toasts.synced"),
      });
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.github.errors.github_unreachable"),
      });
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="flex flex-col rounded-lg border border-subtle bg-surface-1">
      <div className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="flex min-w-0 grow items-center gap-3">
          {installation.account_avatar_url ? (
            <img src={installation.account_avatar_url} alt="" className="size-10 shrink-0 rounded-full object-cover" />
          ) : (
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-layer-2">
              <Github className="size-5" />
            </span>
          )}
          <div className="flex min-w-0 flex-col">
            <span className="truncate text-body-sm-medium text-primary">{installation.account_login}</span>
            <span className="text-caption-md-regular text-tertiary">{accountType}</span>
            {installation.suspended_at && (
              <span className="text-caption-md-medium text-danger-primary">
                {t("workspace_settings.settings.github.suspended")}
              </span>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <AnchorButton
            variant="secondary"
            size="md"
            href={installation.manage_url}
            external
            label={t("workspace_settings.settings.github.manage")}
          />
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            loading={isSyncing}
            onClick={() => void handleSync()}
            label={t("workspace_settings.settings.github.sync")}
          />
          <Button
            variant="danger-outline"
            size="md"
            stretch="auto"
            onClick={onDisconnect}
            label={t("workspace_settings.settings.github.disconnect")}
          />
        </div>
      </div>
      <div className="flex flex-col gap-2 border-t border-subtle p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-body-xs-medium text-primary">
            {t("workspace_settings.settings.github.repositories.title")}
          </span>
          <span className="text-caption-md-regular text-tertiary">{selection}</span>
        </div>
        {installation.repositories.length > 0 ? (
          <ul className="flex flex-col divide-y divide-subtle rounded-md border border-subtle">
            {installation.repositories.map((repository) => (
              <li key={repository.id} className="flex items-center gap-2 px-3 py-2">
                <a
                  href={repository.html_url || `https://github.com/${repository.full_name}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="min-w-0 truncate text-body-xs-regular text-primary hover:underline"
                >
                  {repository.full_name}
                </a>
                {repository.private && (
                  <span className="flex shrink-0 items-center gap-1 text-caption-sm-regular text-tertiary">
                    <LockOutline className="size-3" />
                    {t("workspace_settings.settings.github.repositories.private")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-body-xs-regular text-tertiary">
            {t("workspace_settings.settings.github.repositories.empty")}
          </p>
        )}
      </div>
    </div>
  );
});
