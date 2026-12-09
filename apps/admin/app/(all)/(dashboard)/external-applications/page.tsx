/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useTheme } from "next-themes";
import useSWR from "swr";
// plane internal packages
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { PreferencesOutline } from "@makeplane/propel/icons";
import { Skeleton } from "@plane/blocks/skeleton";
import { resolveGeneralTheme } from "@plane/utils";
// assets
import githubLightModeImage from "@/app/assets/logos/github-black.png?url";
import githubDarkModeImage from "@/app/assets/logos/github-white.png?url";
import googleLogo from "@/app/assets/logos/google-logo.svg?url";
// components
import { AuthenticationMethodCard } from "@/components/authentication/authentication-method-card";
import { PageWrapper } from "@/components/common/page-wrapper";
// hooks
import { useInstance } from "@/hooks/store";
// types
import type { Route } from "./+types/page";

type TFeatureStatus = { key: string; label: string; isOn: boolean };

const featureStatus = (key: string, name: string, isOn: boolean): TFeatureStatus => ({
  key,
  label: `${name} ${isOn ? "on" : "off"}`,
  isOn,
});

function ExternalApplicationConfig(props: { href: string; name: string; features: TFeatureStatus[] }) {
  const { href, name, features } = props;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {features.map((feature) => (
        <Badge key={feature.key} size="sm" variant={feature.isOn ? "success" : "neutral"} label={feature.label} />
      ))}
      <Button
        variant="secondary"
        size="sm"
        stretch="auto"
        nativeButton={false}
        render={<Link href={href} aria-label={`Configure ${name}`} />}
        icon={<Icon icon={PreferencesOutline} tint="tertiary" />}
        label="Configure"
      />
    </div>
  );
}

const ExternalApplicationsPage = observer(function ExternalApplicationsPage(_props: Route.ComponentProps) {
  // store
  const { fetchInstanceConfigurations, formattedConfig, githubApp, fetchGithubApp } = useInstance();
  // theme
  const { resolvedTheme } = useTheme();

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());
  useSWR("INSTANCE_GITHUB_APP", () => fetchGithubApp());

  return (
    <PageWrapper
      header={{
        title: "External applications",
        description: "Connect Plane to Google and GitHub, then choose which features each one powers.",
      }}
    >
      {formattedConfig ? (
        <div className="space-y-3">
          <AuthenticationMethodCard
            name="Google"
            description="Log in with Google and attach files from Google Drive."
            icon={<img src={googleLogo} height={20} width={20} alt="Google Logo" />}
            config={
              <ExternalApplicationConfig
                href="/external-applications/google"
                name="Google"
                features={[
                  featureStatus("login", "Login", formattedConfig.IS_GOOGLE_ENABLED === "1"),
                  featureStatus("drive", "Drive", formattedConfig.IS_GOOGLE_DRIVE_ENABLED === "1"),
                ]}
              />
            }
          />
          <AuthenticationMethodCard
            name="GitHub"
            description="Log in with GitHub and link branches, commits and pull requests to work items."
            icon={
              <img
                src={resolveGeneralTheme(resolvedTheme) === "dark" ? githubDarkModeImage : githubLightModeImage}
                height={20}
                width={20}
                alt="GitHub Logo"
              />
            }
            config={
              <ExternalApplicationConfig
                href="/external-applications/github"
                name="GitHub"
                features={[
                  {
                    key: "app",
                    label: githubApp?.is_configured ? "GitHub App connected" : "No GitHub App",
                    isOn: Boolean(githubApp?.is_configured),
                  },
                  featureStatus("login", "Login", formattedConfig.IS_GITHUB_ENABLED === "1"),
                ]}
              />
            }
          />
        </div>
      ) : (
        <Skeleton className="space-y-3">
          <Skeleton.Item height="64px" />
          <Skeleton.Item height="64px" />
        </Skeleton>
      )}
    </PageWrapper>
  );
});

export const meta: Route.MetaFunction = () => [{ title: "External Applications - God Mode" }];

export default ExternalApplicationsPage;
