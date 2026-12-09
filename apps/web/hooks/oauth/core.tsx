/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useSearchParams } from "next/navigation";
import { useTheme } from "next-themes";
import { API_BASE_URL } from "@plane/constants";
import { ShieldOutline } from "@makeplane/propel/icons";
import type { TOAuthConfigs, TOAuthOption } from "@plane/types";
// assets
import giteaLogo from "@/app/assets/logos/gitea-logo.svg?url";
import GithubLightLogo from "@/app/assets/logos/github-black.png?url";
import GithubDarkLogo from "@/app/assets/logos/github-dark.svg?url";
import gitlabLogo from "@/app/assets/logos/gitlab-logo.svg?url";
import googleLogo from "@/app/assets/logos/google-logo.svg?url";
// hooks
import { useInstance } from "@/hooks/store/use-instance";
import { useTranslation } from "@plane/i18n";

export const useCoreOAuthConfig = (oauthActionText: string): TOAuthConfigs => {
  // translation
  const { t } = useTranslation();
  //router
  const searchParams = useSearchParams();
  // query params
  const next_path = searchParams.get("next_path");
  // theme
  const { resolvedTheme } = useTheme();
  // store hooks
  const { config } = useInstance();
  // derived values
  const isOAuthEnabled =
    (config &&
      (config?.is_google_enabled ||
        config?.is_github_enabled ||
        config?.is_gitlab_enabled ||
        config?.is_gitea_enabled ||
        config?.is_oidc_enabled)) ||
    false;
  const oidcProviderName = config?.oidc_provider_name?.trim() || "OIDC";
  const oAuthOptions: TOAuthOption[] = [
    {
      id: "google",
      text: t("auth.oauth.with_provider", { action: oauthActionText, provider: "Google" }),
      icon: <img src={googleLogo} height={18} width={18} alt={t("auth.oauth.provider_logo", { provider: "Google" })} />,
      onClick: () => {
        window.location.assign(`${API_BASE_URL}/auth/google/${next_path ? `?next_path=${next_path}` : ``}`);
      },
      enabled: config?.is_google_enabled,
    },
    {
      id: "github",
      text: t("auth.oauth.with_provider", { action: oauthActionText, provider: "GitHub" }),
      icon: (
        <img
          src={resolvedTheme === "dark" ? GithubDarkLogo : GithubLightLogo}
          height={18}
          width={18}
          alt={t("auth.oauth.provider_logo", { provider: "GitHub" })}
        />
      ),
      onClick: () => {
        window.location.assign(`${API_BASE_URL}/auth/github/${next_path ? `?next_path=${next_path}` : ``}`);
      },
      enabled: config?.is_github_enabled,
    },
    {
      id: "gitlab",
      text: t("auth.oauth.with_provider", { action: oauthActionText, provider: "GitLab" }),
      icon: <img src={gitlabLogo} height={18} width={18} alt={t("auth.oauth.provider_logo", { provider: "GitLab" })} />,
      onClick: () => {
        window.location.assign(`${API_BASE_URL}/auth/gitlab/${next_path ? `?next_path=${next_path}` : ``}`);
      },
      enabled: config?.is_gitlab_enabled,
    },
    {
      id: "gitea",
      text: t("auth.oauth.with_provider", { action: oauthActionText, provider: "Gitea" }),
      icon: <img src={giteaLogo} height={18} width={18} alt={t("auth.oauth.provider_logo", { provider: "Gitea" })} />,
      onClick: () => {
        window.location.assign(`${API_BASE_URL}/auth/gitea/${next_path ? `?next_path=${next_path}` : ``}`);
      },
      enabled: config?.is_gitea_enabled,
    },
    {
      id: "oidc",
      text: t("auth.oauth.with_provider", { action: oauthActionText, provider: oidcProviderName }),
      icon: <ShieldOutline width={18} height={18} />,
      onClick: () => {
        window.location.assign(`${API_BASE_URL}/auth/oidc/${next_path ? `?next_path=${next_path}` : ``}`);
      },
      enabled: config?.is_oidc_enabled,
    },
  ];

  return {
    isOAuthEnabled,
    oAuthOptions,
  };
};
