/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
// plane internal packages
import { API_BASE_URL, WEB_BASE_URL } from "@plane/constants";
import type { IFormattedInstanceConfiguration } from "@plane/types";
// components
import { CodeBlock } from "@/components/common/code-block";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import type { TCopyField } from "@/components/common/copy-field";
import { OAuthProviderForm } from "@/components/authentication/oauth-provider-form";
// hooks
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";
// local
import { ExternalLink, getGoogleFeatureState } from "./helpers";

type Props = {
  config: IFormattedInstanceConfiguration;
};

type GoogleCredentialsFormValues = Record<
  "GOOGLE_CLIENT_ID" | "GOOGLE_CLIENT_SECRET" | "GOOGLE_DRIVE_API_KEY" | "GOOGLE_DRIVE_APP_ID",
  string
>;

const getOrigin = (url: string): string => {
  try {
    return new URL(url).origin;
  } catch {
    return "";
  }
};

/**
 * The Google Cloud credentials, saved with one button. A credential is only required while a feature that uses it
 * is on, so Drive alone works without the client secret and login alone without the Drive API key and app id.
 */
export function GoogleCredentialsForm(props: Props) {
  const { config } = props;
  // form data
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<GoogleCredentialsFormValues>(
    "Google",
    {
      GOOGLE_CLIENT_ID: config["GOOGLE_CLIENT_ID"] ?? "",
      GOOGLE_CLIENT_SECRET: config["GOOGLE_CLIENT_SECRET"] ?? "",
      GOOGLE_DRIVE_API_KEY: config["GOOGLE_DRIVE_API_KEY"] ?? "",
      GOOGLE_DRIVE_APP_ID: config["GOOGLE_DRIVE_APP_ID"] ?? "",
    },
    "Google credentials saved."
  );
  // which features are on decides which credentials are required
  const { isLoginEnabled, isDriveEnabled } = getGoogleFeatureState(config);

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";
  // The Google Drive Picker runs in the web app, so its origin is the one Google must allow
  const webOriginURL = getOrigin(WEB_BASE_URL) || (typeof window !== "undefined" ? window.location.origin : "");

  const formFields: TControllerInputFormField<GoogleCredentialsFormValues>[] = [
    {
      key: "GOOGLE_CLIENT_ID",
      type: "text",
      label: "Client ID",
      description: (
        <>
          Used by both features. The OAuth client ID from your Google Cloud project.{" "}
          <ExternalLink
            href="https://developers.google.com/identity/protocols/oauth2/javascript-implicit-flow#creatingcred"
            label="Google OAuth client ID documentation"
          >
            Learn more
          </ExternalLink>
        </>
      ),
      placeholder: "840195096245-0p2tstej9j5nc4l8o1ah2dqondscqc1g.apps.googleusercontent.com",
      error: Boolean(errors.GOOGLE_CLIENT_ID),
      required: isLoginEnabled || isDriveEnabled,
    },
    {
      key: "GOOGLE_CLIENT_SECRET",
      type: "password",
      label: "Client secret",
      description: (
        <>
          Used by Log in with Google. Shown next to the client ID in Google Cloud.{" "}
          <ExternalLink
            href="https://developers.google.com/identity/oauth2/web/guides/get-google-api-clientid"
            label="Google OAuth client secret documentation"
          >
            Learn more
          </ExternalLink>
        </>
      ),
      placeholder: "GOCShX-ADp4cI0kPqav1gGCBg5bE02E",
      error: Boolean(errors.GOOGLE_CLIENT_SECRET),
      required: isLoginEnabled,
    },
    {
      key: "GOOGLE_DRIVE_API_KEY",
      type: "text",
      label: "API key",
      description: (
        <>
          Used by Google Drive. Restrict it to the Google Picker API and to this site&apos;s HTTP referrer.{" "}
          <ExternalLink href="https://console.cloud.google.com/apis/credentials" label="Google Cloud API keys">
            Create an API key
          </ExternalLink>
        </>
      ),
      placeholder: "AIzaSyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY",
      error: Boolean(errors.GOOGLE_DRIVE_API_KEY),
      required: isDriveEnabled,
    },
    {
      key: "GOOGLE_DRIVE_APP_ID",
      type: "text",
      label: "App ID (project number)",
      description: (
        <>
          Used by Google Drive. The project number, shown under Project info on the project dashboard.{" "}
          <ExternalLink href="https://console.cloud.google.com/home/dashboard" label="Google Cloud project dashboard">
            Open the dashboard
          </ExternalLink>
        </>
      ),
      placeholder: "840195096245",
      error: Boolean(errors.GOOGLE_DRIVE_APP_ID),
      required: isDriveEnabled,
    },
  ];

  const serviceDetails: TCopyField[] = [
    {
      key: "Origin_URL",
      label: "Origin URL",
      url: originURL,
      description: (
        <p>
          For Log in with Google. Paste this into the OAuth client&apos;s{" "}
          <CodeBlock darkerShade>Authorized JavaScript origins</CodeBlock>{" "}
          <ExternalLink
            href="https://console.cloud.google.com/apis/credentials/oauthclient"
            label="Google Cloud Console OAuth client credentials"
          >
            here.
          </ExternalLink>
        </p>
      ),
    },
  ];

  const webServiceDetails: TCopyField[] = [
    {
      key: "Callback_URI",
      label: "Callback URI",
      url: `${originURL}/auth/google/callback/`,
      description: (
        <p>
          For Log in with Google. Paste this into the OAuth client&apos;s{" "}
          <CodeBlock darkerShade>Authorized redirect URIs</CodeBlock>{" "}
          <ExternalLink
            href="https://console.cloud.google.com/apis/credentials/oauthclient"
            label="Google Cloud Console OAuth client credentials"
          >
            here.
          </ExternalLink>
        </p>
      ),
    },
    {
      key: "Web_app_origin",
      label: "Web app origin",
      url: webOriginURL,
      description: (
        <p>
          For Google Drive. Paste this into the same OAuth client&apos;s{" "}
          <CodeBlock darkerShade>Authorized JavaScript origins</CodeBlock> and use it as the API key&apos;s HTTP
          referrer (<CodeBlock darkerShade>{`${webOriginURL}/*`}</CodeBlock>).
        </p>
      ),
    },
  ];

  return (
    <OAuthProviderForm
      providerName="Google"
      control={control}
      formFields={formFields}
      onSave={onSave}
      serviceDetails={serviceDetails}
      webServiceDetails={webServiceDetails}
      backHref="/external-applications"
    />
  );
}
