/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
import { observer } from "mobx-react";
import { useTheme } from "next-themes";
import useSWR from "swr";
// plane internal packages
import { Badge } from "@makeplane/propel/components/badge";
import { Collapsible } from "@makeplane/propel/components/collapsible";
import { API_BASE_URL } from "@plane/constants";
import { resolveGeneralTheme } from "@plane/utils";
// assets
import githubLightModeImage from "@/app/assets/logos/github-black.png?url";
import githubDarkModeImage from "@/app/assets/logos/github-white.png?url";
// components
import { AuthenticationMethodCard } from "@/components/authentication/authentication-method-card";
import { PlaneProvidedDetails } from "@/components/authentication/plane-provided-details";
import { CodeBlock } from "@/components/common/code-block";
import type { TCopyField } from "@/components/common/copy-field";
import { PageWrapper } from "@/components/common/page-wrapper";
import { ExternalApplicationFeatureRow } from "@/components/external-applications/feature-row";
import { ExternalApplicationSection } from "@/components/external-applications/section";
import { Skeleton } from "@plane/blocks/skeleton";
// hooks
import { useInstance } from "@/hooks/store";
// types
import type { Route } from "./+types/page";
// local
import { GithubAppSection } from "./app-section";
import { hasGithubLoginCredentials, isGithubLoginUsingApp } from "./helpers";
import { GithubLoginFeature } from "./login-feature";
import { GithubOAuthAppForm } from "./oauth-app-form";

const OAUTH_APP_SETTINGS_URL = "https://github.com/settings/applications/new";

const GithubExternalApplicationPage = observer(function GithubExternalApplicationPage(_props: Route.ComponentProps) {
  // store
  const { fetchInstanceConfigurations, formattedConfig, githubApp } = useInstance();
  // theme
  const { resolvedTheme } = useTheme();
  // derived values
  const usesGithubApp = isGithubLoginUsingApp(formattedConfig);
  const isGithubAppConnected = Boolean(githubApp?.is_configured);

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";

  const serviceDetails: TCopyField[] = [
    {
      key: "Origin_URL",
      label: "Origin URL",
      url: originURL,
      description: usesGithubApp ? (
        <>Not needed with the GitHub App.</>
      ) : (
        <>
          For an OAuth App: paste this into its <CodeBlock darkerShade>Homepage URL</CodeBlock> field{" "}
          <a
            href={OAUTH_APP_SETTINGS_URL}
            target="_blank"
            className="text-accent-primary hover:underline"
            rel="noreferrer"
            aria-label="GitHub OAuth application settings"
          >
            here.
          </a>
        </>
      ),
    },
  ];

  const webServiceDetails: TCopyField[] = [
    {
      key: "Callback_URI",
      label: "Callback URI",
      url: `${originURL}/auth/github/callback/`,
      description: usesGithubApp ? (
        <>Already registered as a callback URL of the GitHub App.</>
      ) : (
        <>
          For an OAuth App: paste this into its <CodeBlock darkerShade>Authorization callback URL</CodeBlock> field{" "}
          <a
            href={OAUTH_APP_SETTINGS_URL}
            target="_blank"
            className="text-accent-primary hover:underline"
            rel="noreferrer"
            aria-label="GitHub OAuth application settings"
          >
            here.
          </a>
        </>
      ),
    },
  ];

  return (
    <PageWrapper
      customHeader={
        <AuthenticationMethodCard
          name="GitHub"
          description="Connect a GitHub App to Plane, then turn on the features you want to use."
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
      {formattedConfig ? (
        <div className="flex flex-col gap-10">
          <ExternalApplicationSection
            title="Credentials"
            description="One GitHub App per instance, owned by your GitHub account or organization. Plane creates it for you and stores its credentials."
          >
            <div className="grid w-full grid-cols-2 gap-x-8 gap-y-8">
              <div className="col-span-2 flex flex-col gap-y-6 pt-1 md:col-span-1">
                <div className="text-h6-medium text-primary">GitHub App</div>
                <GithubAppSection />
                {/* Without the GitHub App, Log in with GitHub can run on a separately registered OAuth App */}
                {!usesGithubApp && (
                  <Collapsible
                    defaultOpen={!isGithubAppConnected && hasGithubLoginCredentials(formattedConfig)}
                    trigger={<span className="text-body-sm-medium">Advanced: use an OAuth App instead</span>}
                  >
                    <GithubOAuthAppForm key={formattedConfig.GITHUB_CLIENT_ID} config={formattedConfig} />
                  </Collapsible>
                )}
              </div>
              <div className="col-span-2 md:col-span-1">
                <PlaneProvidedDetails
                  providerName="GitHub"
                  serviceDetails={serviceDetails}
                  webServiceDetails={webServiceDetails}
                />
              </div>
            </div>
          </ExternalApplicationSection>
          <ExternalApplicationSection
            title="Features"
            description="Each feature is switched on separately and saved right away. A feature can be turned on once the credentials it needs are saved."
          >
            <div className="flex flex-col gap-3">
              <GithubLoginFeature usesGithubApp={usesGithubApp} />
              <ExternalApplicationFeatureRow
                title="Link branches, commits and pull requests to work items"
                description="Branches, commits and pull requests that mention a work item ID (for example PROJ-12) are linked to that work item. Each workspace turns it on in Workspace settings → GitHub."
                missingRequirements={
                  isGithubAppConnected ? undefined : "Requires the GitHub App. Create it under Credentials."
                }
                status={
                  isGithubAppConnected ? (
                    <Badge size="sm" variant="success" label="Available" />
                  ) : (
                    <Badge size="sm" variant="neutral" label="Unavailable" />
                  )
                }
              />
            </div>
          </ExternalApplicationSection>
        </div>
      ) : (
        <Skeleton className="space-y-8">
          <Skeleton.Item height="50px" width="25%" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" />
          <Skeleton.Item height="50px" width="50%" />
        </Skeleton>
      )}
    </PageWrapper>
  );
});

export const meta: Route.MetaFunction = () => [{ title: "GitHub - God Mode" }];

export default GithubExternalApplicationPage;
