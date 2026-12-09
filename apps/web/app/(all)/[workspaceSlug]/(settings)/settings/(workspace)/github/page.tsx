/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Github } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import { DisconnectGitHubModal, GitHubInstallationCard } from "@/components/workspace/settings/github";
// hooks
import { useInstance } from "@/hooks/store/use-instance";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useWorkspaceGitHub } from "@/hooks/store/use-workspace-github";
import { useUserPermissions } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// local imports
import type { Route } from "./+types/page";
import { GitHubWorkspaceSettingsHeader } from "./header";

// Error codes the setup callback (/api/github/installations/callback/) redirects back with
const CALLBACK_ERRORS = new Set([
  "invalid_state",
  "expired_state",
  "wrong_user",
  "not_admin",
  "install_requested",
  "invalid_request",
  "installation_linked_elsewhere",
  "installation_not_linked",
  "github_unreachable",
  "installation_not_found",
  "installation_too_old",
  "sync_failed",
]);

const WorkspaceGitHubSettingsPage = observer(function WorkspaceGitHubSettingsPage({ params }: Route.ComponentProps) {
  const { workspaceSlug } = params;
  // states
  const [isConnecting, setIsConnecting] = useState(false);
  const [isDisconnectOpen, setIsDisconnectOpen] = useState(false);
  const handledCallback = useRef(false);
  // router
  const router = useAppRouter();
  const searchParams = useSearchParams();
  // store hooks
  const { t } = useTranslation();
  const { config } = useInstance();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { fetchInstallation, getInstallation, fetchConnectUrl } = useWorkspaceGitHub();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const data = getInstallation(workspaceSlug);
  const installation = data?.installation;
  const isAppConfigured = !!config?.github_app_name || !!data?.is_app_configured;
  const title = t("workspace_settings.settings.github.title");
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${title}` : undefined;
  const callbackResult = searchParams.get("github");
  const callbackError = searchParams.get("github_error");

  useSWR(isAdmin ? `WORKSPACE_GITHUB_INSTALLATION_${workspaceSlug}` : null, () => fetchInstallation(workspaceSlug), {
    revalidateOnFocus: false,
  });

  // Result of the GitHub setup callback, shown once and dropped from the URL
  useEffect(() => {
    if (handledCallback.current || (!callbackResult && !callbackError)) return;
    handledCallback.current = true;
    if (callbackError) {
      const key = CALLBACK_ERRORS.has(callbackError) ? callbackError : "invalid_request";
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t(`workspace_settings.settings.github.errors.${key}`),
      });
    } else {
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.github.toasts.connected"),
      });
    }
    router.replace(`/${workspaceSlug}/settings/github`);
  }, [callbackResult, callbackError, router, t, workspaceSlug]);

  const handleConnect = async () => {
    setIsConnecting(true);
    try {
      const url = await fetchConnectUrl(workspaceSlug);
      window.location.assign(url);
    } catch {
      setIsConnecting(false);
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    }
  };

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<GitHubWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <DisconnectGitHubModal
        workspaceSlug={workspaceSlug}
        account={installation?.account_login}
        isOpen={isDisconnectOpen}
        onClose={() => setIsDisconnectOpen(false)}
      />
      <div className="flex w-full flex-col gap-4">
        <SettingsHeading title={title} description={t("workspace_settings.settings.github.description")} />
        {!data ? (
          <Loader className="space-y-2">
            <Loader.Item height="72px" />
            <Loader.Item height="120px" />
          </Loader>
        ) : installation ? (
          <GitHubInstallationCard
            workspaceSlug={workspaceSlug}
            installation={installation}
            onDisconnect={() => setIsDisconnectOpen(true)}
          />
        ) : !isAppConfigured ? (
          <p className="rounded-lg border border-subtle bg-surface-1 px-4 py-3 text-body-xs-regular text-secondary">
            {t("workspace_settings.settings.github.not_configured")}
          </p>
        ) : (
          <div className="flex flex-col gap-3 rounded-lg border border-subtle bg-surface-1 p-4 sm:flex-row sm:items-center">
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-layer-2">
              <Github className="size-5" />
            </span>
            <div className="flex min-w-0 grow flex-col gap-0.5">
              <span className="text-body-sm-medium text-primary">
                {t("workspace_settings.settings.github.not_connected.title")}
              </span>
              <span className="text-body-xs-regular text-tertiary">
                {t("workspace_settings.settings.github.not_connected.description")}
              </span>
            </div>
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              loading={isConnecting}
              onClick={() => void handleConnect()}
              label={t("workspace_settings.settings.github.connect")}
            />
          </div>
        )}
        <div className="flex flex-col gap-1 rounded-lg border border-subtle px-4 py-3">
          <span className="text-body-xs-medium text-primary">
            {t("workspace_settings.settings.github.how_it_works.title")}
          </span>
          <p className="text-body-xs-regular text-secondary">
            {t("workspace_settings.settings.github.how_it_works.description", { example: "PROJ-12" })}
          </p>
        </div>
      </div>
    </SettingsContentWrapper>
  );
});

export default WorkspaceGitHubSettingsPage;
