/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import { useTheme } from "next-themes";
import useSWR from "swr";
// plane internal packages
import { Switch } from "@makeplane/propel/components/switch";
import { resolveGeneralTheme } from "@plane/utils";
// assets
import githubLightModeImage from "@/app/assets/logos/github-black.png?url";
import githubDarkModeImage from "@/app/assets/logos/github-white.png?url";
// components
import { AuthenticationMethodCard } from "@/components/authentication/authentication-method-card";
import { PageWrapper } from "@/components/common/page-wrapper";
import { Skeleton } from "@plane/blocks/skeleton";
import { setPromiseToast } from "@plane/blocks/toast";
// hooks
import { useInstance } from "@/hooks/store";
// types
import type { Route } from "./+types/page";
// local
import { GithubAppSection } from "./app-section";
import { InstanceGithubConfigForm } from "./form";

function GithubPageSection(props: { title: string; description: string; actions?: ReactNode; children: ReactNode }) {
  const { title, description, actions, children } = props;
  return (
    <section className="flex flex-col gap-5">
      <div className="flex items-start justify-between gap-4 border-b border-subtle pb-3">
        <div className="min-w-0 space-y-1">
          <h3 className="text-h6-medium text-primary">{title}</h3>
          <p className="text-body-xs-regular text-tertiary">{description}</p>
        </div>
        {actions && <div className="shrink-0">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

const InstanceGithubAuthenticationPage = observer(function InstanceGithubAuthenticationPage(
  _props: Route.ComponentProps
) {
  // store
  const { fetchInstanceConfigurations, formattedConfig, updateInstanceConfigurations } = useInstance();
  // state
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  // theme
  const { resolvedTheme } = useTheme();
  // config
  const enableGithubConfig = formattedConfig?.IS_GITHUB_ENABLED ?? "";
  const isGithubEnabled = enableGithubConfig === "1";
  const isLoginConfigured = !!formattedConfig?.GITHUB_CLIENT_ID && !!formattedConfig?.GITHUB_CLIENT_SECRET;
  // the GitHub App's OAuth credentials are written to GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET
  const usesGithubApp =
    !!formattedConfig?.GITHUB_APP_CLIENT_ID &&
    formattedConfig.GITHUB_APP_CLIENT_ID === formattedConfig.GITHUB_CLIENT_ID;

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  const updateConfig = async (key: "IS_GITHUB_ENABLED", value: string) => {
    setIsSubmitting(true);

    const payload = {
      [key]: value,
    };

    const updateConfigPromise = updateInstanceConfigurations(payload);

    setPromiseToast(updateConfigPromise, {
      loading: "Saving Configuration",
      success: {
        title: "Configuration saved",
        message: () => `Log in with GitHub is now ${value === "1" ? "active" : "disabled"}.`,
      },
      error: {
        title: "Error",
        message: () => "Failed to save configuration",
      },
    });

    try {
      await updateConfigPromise;
    } catch (err) {
      console.error(err);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <PageWrapper
      customHeader={
        <AuthenticationMethodCard
          name="GitHub"
          description="Connect a GitHub App to Plane and let members log in or sign up with their GitHub accounts."
          icon={
            <img
              src={resolveGeneralTheme(resolvedTheme) === "dark" ? githubDarkModeImage : githubLightModeImage}
              height={24}
              width={24}
              alt="GitHub Logo"
            />
          }
          config={null}
          withBorder={false}
        />
      }
    >
      <div className="flex flex-col gap-10">
        <GithubPageSection
          title="GitHub App"
          description="One GitHub App per instance, owned by your account or organization."
        >
          <GithubAppSection />
        </GithubPageSection>
        <GithubPageSection
          title="Log in with GitHub"
          description={
            usesGithubApp
              ? "Uses the GitHub App's credentials. Turn it on to show the GitHub button on the login screen."
              : "Uses the GitHub App's credentials once you create one, or the OAuth application below."
          }
          actions={
            <Switch
              aria-label="Enable Log in with GitHub"
              checked={isGithubEnabled}
              onCheckedChange={() => {
                void updateConfig("IS_GITHUB_ENABLED", isGithubEnabled ? "0" : "1");
              }}
              size="sm"
              disabled={isSubmitting || !formattedConfig || (!isGithubEnabled && !isLoginConfigured)}
            />
          }
        >
          {formattedConfig ? (
            <InstanceGithubConfigForm
              key={usesGithubApp ? "github-app" : "oauth-app"}
              config={formattedConfig}
              usesGithubApp={usesGithubApp}
            />
          ) : (
            <Skeleton className="space-y-8">
              <Skeleton.Item height="50px" width="25%" />
              <Skeleton.Item height="50px" />
              <Skeleton.Item height="50px" />
              <Skeleton.Item height="50px" />
              <Skeleton.Item height="50px" width="50%" />
            </Skeleton>
          )}
        </GithubPageSection>
      </div>
    </PageWrapper>
  );
});

export const meta: Route.MetaFunction = () => [{ title: "GitHub - God Mode" }];

export default InstanceGithubAuthenticationPage;
