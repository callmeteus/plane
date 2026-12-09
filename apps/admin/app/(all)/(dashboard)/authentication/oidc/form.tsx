/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { isEmpty } from "lodash-es";
// plane internal packages
import { API_BASE_URL } from "@plane/constants";
import type { IFormattedInstanceConfiguration, TInstanceOidcAuthenticationConfigurationKeys } from "@plane/types";
// components
import { CodeBlock } from "@/components/common/code-block";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import type { TControllerSwitchFormField } from "@/components/common/controller-switch";
import type { TCopyField } from "@/components/common/copy-field";
import { OAuthProviderForm } from "@/components/authentication/oauth-provider-form";
// hooks
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";

type Props = {
  config: IFormattedInstanceConfiguration;
};

type OidcConfigFormValues = Record<TInstanceOidcAuthenticationConfigurationKeys, string>;

const OIDC_FORM_SWITCH_FIELD: TControllerSwitchFormField<OidcConfigFormValues> = {
  name: "ENABLE_OIDC_SYNC",
  label: "the OIDC provider",
};

const OIDC_ADDITIONAL_SWITCH_FIELDS: TControllerSwitchFormField<OidcConfigFormValues>[] = [
  {
    name: "OIDC_ALLOW_SIGNUP",
    label: "OIDC",
    text: "Create accounts on first login",
    description: "People who sign in through this provider get a Plane account even when public sign-up is turned off.",
  },
];

export function InstanceOidcConfigForm(props: Props) {
  const { config } = props;
  // form data
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<OidcConfigFormValues>("OIDC", {
    OIDC_PROVIDER_NAME: config["OIDC_PROVIDER_NAME"],
    OIDC_ISSUER_URL: config["OIDC_ISSUER_URL"],
    OIDC_CLIENT_ID: config["OIDC_CLIENT_ID"],
    OIDC_CLIENT_SECRET: config["OIDC_CLIENT_SECRET"],
    OIDC_ALLOW_SIGNUP: config["OIDC_ALLOW_SIGNUP"] || "1",
    ENABLE_OIDC_SYNC: config["ENABLE_OIDC_SYNC"] || "0",
    // an empty value is a choice (feature off), so only a missing key falls back to the default
    OIDC_GROUPS_CLAIM: config["OIDC_GROUPS_CLAIM"] ?? "groups",
  });

  const originURL = !isEmpty(API_BASE_URL) ? API_BASE_URL : typeof window !== "undefined" ? window.location.origin : "";

  const OIDC_FORM_FIELDS: TControllerInputFormField<OidcConfigFormValues>[] = [
    {
      key: "OIDC_PROVIDER_NAME",
      type: "text",
      label: "Provider name",
      description: (
        <>
          Shown on the login button as &quot;Continue with &lt;name&gt;&quot;. Leave it empty to show &quot;OIDC&quot;.
        </>
      ),
      placeholder: "Authentik",
      error: Boolean(errors.OIDC_PROVIDER_NAME),
      required: false,
    },
    {
      key: "OIDC_ISSUER_URL",
      type: "text",
      label: "Issuer URL",
      description: (
        <>
          The issuer URL of your provider. Plane reads{" "}
          <CodeBlock darkerShade>&lt;issuer&gt;/.well-known/openid-configuration</CodeBlock>.
        </>
      ),
      placeholder: "https://auth.example.com/application/o/plane/",
      error: Boolean(errors.OIDC_ISSUER_URL),
      required: true,
    },
    {
      key: "OIDC_CLIENT_ID",
      type: "text",
      label: "Client ID",
      description: <>You will get this from the OAuth2/OpenID application you created in your provider.</>,
      placeholder: "plane",
      error: Boolean(errors.OIDC_CLIENT_ID),
      required: true,
    },
    {
      key: "OIDC_CLIENT_SECRET",
      type: "password",
      label: "Client secret",
      description: <>Your client secret is found in the same application settings as the client ID.</>,
      placeholder: "9b0050f94ec1b744e32ce79ea4ffacd40d4119cb",
      error: Boolean(errors.OIDC_CLIENT_SECRET),
      required: true,
    },
    {
      key: "OIDC_GROUPS_CLAIM",
      type: "text",
      label: "Groups claim",
      description: (
        <>
          Claim with the user&apos;s groups. Plane adds people to the workspaces linked to their groups at every sign
          in. Leave empty to turn it off.
        </>
      ),
      placeholder: "groups",
      error: Boolean(errors.OIDC_GROUPS_CLAIM),
      required: false,
    },
  ];

  const OIDC_SERVICE_FIELD: TCopyField[] = [
    {
      key: "Callback_URI",
      label: "Callback URI",
      url: `${originURL}/auth/oidc/callback/`,
      description: (
        <>
          We will auto-generate this. Paste this into the <CodeBlock darkerShade>Redirect URI</CodeBlock> field of your
          provider&apos;s application.
        </>
      ),
    },
  ];

  return (
    <OAuthProviderForm
      providerName="OIDC"
      control={control}
      formFields={OIDC_FORM_FIELDS}
      switchField={OIDC_FORM_SWITCH_FIELD}
      additionalSwitchFields={OIDC_ADDITIONAL_SWITCH_FIELDS}
      onSave={onSave}
      serviceDetails={OIDC_SERVICE_FIELD}
    />
  );
}
