/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { WorkspaceAvatar } from "@makeplane/propel/components/workspace-avatar";
import { Github, TickCircleOutline } from "@makeplane/propel/icons";
import { PlaneLogo } from "@plane/blocks/icons";
import { setToast } from "@plane/blocks/toast";
import { API_BASE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { getFileURL, truncateText } from "@plane/utils";
// components
import { BrandLogo } from "@/components/common/brand-logo";
import { LogoSpinner } from "@/components/common/logo-spinner";
// hooks
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
// wrappers
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
// services
import { WorkspaceGitHubService } from "@/services/workspace-github.service";

const workspaceGitHubService = new WorkspaceGitHubService();

// Error codes of the setup callback and of the pending installation endpoint that have a message
const KNOWN_ERRORS = new Set([
  "invalid_state",
  "expired_state",
  "invalid_token",
  "expired_token",
  "not_admin",
  "install_requested",
  "invalid_request",
  "installation_linked_elsewhere",
  "installation_not_linked",
  "github_unreachable",
  "installation_not_found",
  "installation_too_old",
]);

const errorKey = (error: unknown): string => {
  const code = typeof error === "string" ? error : (error as { error?: unknown } | undefined)?.error;
  return typeof code === "string" && KNOWN_ERRORS.has(code) ? code : "invalid_request";
};

/**
 * The GitHub App was installed straight from GitHub (no Plane `state`): the setup callback verified the
 * installation and sent a signed token here, and the user picks which of the workspaces they admin gets it.
 * Also shows the callback errors that have no workspace to go back to.
 */
const GitHubInstallationPage = observer(function GitHubInstallationPage() {
  // router
  const router = useAppRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const installationId = searchParams.get("installation_id") ?? "";
  const callbackError = searchParams.get("github_error");
  // store hooks
  const { t } = useTranslation();
  const { data: currentUser } = useUser();
  // states
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const [isLinking, setIsLinking] = useState(false);
  // back from signing in: the setup callback checks the installation again, now for this user
  const isResuming = !token && !callbackError && /^\d+$/.test(installationId);

  useEffect(() => {
    if (!isResuming) return;
    const query = new URLSearchParams({ installation_id: installationId, setup_action: "install" });
    window.location.replace(`${API_BASE_URL}/api/github/installations/callback/?${query.toString()}`);
  }, [isResuming, installationId]);

  const { data: pending, error: pendingError } = useSWR(
    token && !callbackError ? `GITHUB_PENDING_INSTALLATION_${token}` : null,
    () => workspaceGitHubService.fetchPendingInstallation(token),
    { revalidateOnFocus: false, shouldRetryOnError: false }
  );
  const workspaces = pending?.workspaces ?? [];
  const onlyWorkspaceSlug = workspaces.length === 1 ? workspaces[0].slug : null;
  const workspaceSlug = selectedSlug ?? onlyWorkspaceSlug;

  const handleConnect = async () => {
    if (!workspaceSlug) return;
    setIsLinking(true);
    try {
      const result = await workspaceGitHubService.linkPendingInstallation(token, workspaceSlug);
      const query = result.sync_failed ? "github_error=sync_failed" : "github=connected";
      router.push(`/${result.workspace_slug}/settings/github?${query}`);
    } catch (error) {
      setIsLinking(false);
      setToast({
        type: "error",
        title: t("workspace_settings.settings.github.pick_workspace.error_title"),
        message: t(`workspace_settings.settings.github.errors.${errorKey(error)}`),
      });
    }
  };

  const error =
    callbackError ?? (pendingError ? errorKey(pendingError) : !token && !isResuming ? "invalid_token" : null);

  const renderContent = () => {
    if (error)
      return (
        <div className="flex w-full max-w-[32rem] flex-col gap-4">
          <h4 className="text-h4-semibold">{t("workspace_settings.settings.github.pick_workspace.error_title")}</h4>
          <p className="text-body-sm-regular text-secondary">
            {t(`workspace_settings.settings.github.errors.${errorKey(error)}`)}
          </p>
          <div>
            <Button
              variant="secondary"
              size="md"
              stretch="auto"
              nativeButton={false}
              render={<Link href="/" />}
              label={t("back_to_home")}
            />
          </div>
        </div>
      );

    if (isResuming || !pending)
      return (
        <div className="flex w-full items-center justify-center gap-3 text-body-sm-regular text-secondary sm:justify-start">
          <LogoSpinner />
          {isResuming && <span>{t("workspace_settings.settings.github.pick_workspace.checking")}</span>}
        </div>
      );

    const account = pending.account_login;
    return (
      <div className="flex w-full max-w-[32rem] flex-col gap-6">
        <div className="flex items-center gap-3">
          <span className="grid size-10 shrink-0 place-items-center overflow-hidden rounded-full bg-layer-2">
            {pending.account_avatar_url ? (
              <img src={pending.account_avatar_url} alt="" className="size-full object-cover" />
            ) : (
              <Github className="size-5" />
            )}
          </span>
          <h4 className="min-w-0 text-h4-semibold break-words">
            {t("workspace_settings.settings.github.pick_workspace.title", { account })}
          </h4>
        </div>
        {workspaces.length === 0 ? (
          <>
            <p className="text-body-sm-regular text-secondary">
              {t("workspace_settings.settings.github.pick_workspace.no_workspaces", { account })}
            </p>
            <div>
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                nativeButton={false}
                render={<Link href="/" />}
                label={t("back_to_home")}
              />
            </div>
          </>
        ) : (
          <>
            <p className="text-body-sm-regular text-secondary">
              {t("workspace_settings.settings.github.pick_workspace.description", { account })}
            </p>
            <div
              role="radiogroup"
              aria-label={t("workspace_settings.settings.github.pick_workspace.workspace_label")}
              className="flex max-h-[40vh] flex-col gap-2 overflow-y-auto"
            >
              {workspaces.map((workspace) => {
                const isSelected = workspace.slug === workspaceSlug;
                return (
                  <button
                    key={workspace.id}
                    type="button"
                    role="radio"
                    aria-checked={isSelected}
                    className={`flex w-full items-center gap-3 rounded-sm border px-3.5 py-3 text-left ${
                      isSelected ? "border-accent-strong" : "border-subtle hover:bg-layer-1"
                    }`}
                    onClick={() => setSelectedSlug(workspace.slug)}
                  >
                    <span className="flex-shrink-0">
                      <WorkspaceAvatar
                        size="lg"
                        src={getFileURL(workspace.logo_url ?? "")}
                        alt={workspace.name}
                        aria-hidden
                      />
                    </span>
                    <span className="block min-w-0 flex-1 text-body-xs-medium">{truncateText(workspace.name, 40)}</span>
                    <span className={`flex-shrink-0 ${isSelected ? "text-accent-primary" : "text-secondary"}`}>
                      <TickCircleOutline className="h-5 w-5" />
                    </span>
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                label={t("workspace_settings.settings.github.pick_workspace.confirm")}
                onClick={() => void handleConnect()}
                disabled={!workspaceSlug || isLinking}
                loading={isLinking}
              />
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                nativeButton={false}
                render={<Link href="/" />}
                label={t("back_to_home")}
              />
            </div>
          </>
        )}
      </div>
    );
  };

  return (
    <AuthenticationWrapper>
      <div className="flex h-full flex-col gap-y-2 overflow-hidden bg-surface-1 sm:flex-row sm:gap-y-0">
        <div className="relative h-1/6 flex-shrink-0 sm:w-2/12 md:w-3/12 lg:w-1/5">
          <div className="absolute top-1/2 left-0 h-[0.5px] w-full -translate-y-1/2 border-b-[0.5px] border-subtle sm:top-0 sm:left-1/2 sm:h-screen sm:w-[0.5px] sm:-translate-x-1/2 sm:translate-y-0 sm:border-r-[0.5px] md:left-1/3" />
          <Link
            className="absolute top-1/2 left-5 grid -translate-y-1/2 place-items-center px-3 sm:top-12 sm:left-1/2 sm:-translate-x-[15px] sm:translate-y-0 sm:px-0 sm:py-5 md:left-1/3"
            href="/"
          >
            <BrandLogo
              variant="mark"
              className="h-9 max-w-36"
              fallback={<PlaneLogo className="h-9 w-auto text-primary" />}
            />
          </Link>
          <div className="absolute top-1/4 right-4 -translate-y-1/2 text-body-xs-regular text-primary sm:fixed sm:top-12 sm:right-16 sm:translate-y-0 sm:py-5">
            {currentUser?.email}
          </div>
        </div>
        <div className="relative flex h-full justify-center px-4 pb-8 sm:w-10/12 sm:items-center sm:justify-start sm:p-0 sm:pr-[8.33%] md:w-9/12 lg:w-4/5">
          {renderContent()}
        </div>
      </div>
    </AuthenticationWrapper>
  );
});

export default GitHubInstallationPage;
