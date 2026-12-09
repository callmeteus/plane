/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// assets
import GoogleLogo from "@/app/assets/logos/google-logo.svg?url";
// components
import { AuthenticationMethodCard } from "@/components/authentication/authentication-method-card";
import { PageWrapper } from "@/components/common/page-wrapper";
import { ExternalApplicationSection } from "@/components/external-applications/section";
import { Skeleton } from "@plane/blocks/skeleton";
// hooks
import { useInstance } from "@/hooks/store";
// types
import type { Route } from "./+types/page";
// local
import { GoogleCredentialsForm } from "./credentials-form";
import { GoogleFeatures } from "./features";

const GoogleExternalApplicationPage = observer(function GoogleExternalApplicationPage(_props: Route.ComponentProps) {
  // store
  const { fetchInstanceConfigurations, formattedConfig } = useInstance();

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  return (
    <PageWrapper
      customHeader={
        <AuthenticationMethodCard
          name="Google"
          description="Connect a Google Cloud OAuth client to Plane, then turn on the features you want to use."
          icon={<img src={GoogleLogo} height={24} width={24} alt="Google Logo" />}
          config={null}
          withBorder={false}
        />
      }
    >
      {formattedConfig ? (
        <div className="flex flex-col gap-10">
          <ExternalApplicationSection
            title="Credentials"
            description="From your Google Cloud project. Only the credentials of the features that are on are required."
          >
            <GoogleCredentialsForm config={formattedConfig} />
          </ExternalApplicationSection>
          <ExternalApplicationSection
            title="Features"
            description="Each feature is switched on separately and saved right away. A feature can be turned on once the credentials it needs are saved."
          >
            <GoogleFeatures />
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

export const meta: Route.MetaFunction = () => [{ title: "Google - God Mode" }];

export default GoogleExternalApplicationPage;
