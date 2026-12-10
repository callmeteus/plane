/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useFormState } from "react-hook-form";
// plane internal packages
import { Button } from "@makeplane/propel/components/button";
import type { IFormattedInstanceConfiguration } from "@plane/types";
// components
import { ControllerInput } from "@/components/common/controller-input";
import { ExternalApplicationFeatureRow } from "@/components/external-applications/feature-row";
// hooks
import { useInstance } from "@/hooks/store";
import { useInstanceConfigToggle } from "@/hooks/use-instance-config-toggle";
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";
// local
import { hasGithubLoginCredentials } from "./helpers";

type GithubOrganizationFormValues = Record<"GITHUB_ORGANIZATION_ID", string>;

function GithubOrganizationForm(props: { config: IFormattedInstanceConfiguration; usesGithubApp: boolean }) {
  const { config, usesGithubApp } = props;
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<GithubOrganizationFormValues>(
    "GitHub",
    { GITHUB_ORGANIZATION_ID: config["GITHUB_ORGANIZATION_ID"] ?? "" },
    "Log in with GitHub settings saved."
  );
  const { isDirty, isSubmitting } = useFormState({ control });

  return (
    <div className="flex max-w-xl flex-col gap-3">
      <ControllerInput
        control={control}
        type="text"
        name="GITHUB_ORGANIZATION_ID"
        label="Allowed organization"
        description={
          <>
            Optional. Only members of this GitHub organization (its login, as in github.com/&lt;login&gt;) can log in.
            {usesGithubApp && " With the GitHub App, it must be the organization the app is installed on."}
          </>
        }
        placeholder="acme"
        error={Boolean(errors.GITHUB_ORGANIZATION_ID)}
        required={false}
      />
      <div>
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          onClick={(e) => void onSave(e)}
          loading={isSubmitting}
          disabled={!isDirty}
          label={isSubmitting ? "Saving" : "Save"}
        />
      </div>
    </div>
  );
}

type Props = {
  // the login runs on the GitHub App's OAuth credentials
  usesGithubApp: boolean;
};

/** "Log in with GitHub": the switch, the allowed organization and the sign-in sync. */
export const GithubLoginFeature = observer(function GithubLoginFeature(props: Props) {
  const { usesGithubApp } = props;
  // store
  const { formattedConfig, githubApp } = useInstance();
  const { isSubmitting, setConfig } = useInstanceConfigToggle();
  // derived values
  const isLoginEnabled = formattedConfig?.IS_GITHUB_ENABLED === "1";
  const isSyncEnabled = formattedConfig?.ENABLE_GITHUB_SYNC === "1";
  const hasCredentials = hasGithubLoginCredentials(formattedConfig);
  const missingRequirements = hasCredentials
    ? undefined
    : githubApp?.is_configured
      ? "Requires a client ID and secret. Add them under Credentials and save."
      : "Requires the GitHub App. Create it under Credentials, or use an OAuth App instead (Advanced).";

  return (
    <ExternalApplicationFeatureRow
      title="Log in with GitHub"
      description="Members log in or sign up for Plane with their GitHub accounts."
      missingRequirements={missingRequirements}
      toggle={{
        checked: isLoginEnabled,
        disabled: isSubmitting,
        onCheckedChange: (checked) => void setConfig("IS_GITHUB_ENABLED", checked, "Log in with GitHub"),
      }}
    >
      {formattedConfig && (hasCredentials || isLoginEnabled) && (
        <div className="flex flex-col gap-4 border-l-2 border-subtle pl-4">
          {usesGithubApp && githubApp?.permissions_url && (
            <div className="rounded-md bg-layer-1 px-4 py-3 text-body-xs-regular text-secondary">
              <span className="text-body-xs-medium text-primary">Check on GitHub: </span>
              apps created before this version didn&apos;t ask for it, so if the login fails to read the email, open the
              app&apos;s{" "}
              <a
                href={githubApp.permissions_url}
                target="_blank"
                rel="noreferrer"
                className="text-accent-primary hover:underline"
              >
                Permissions &amp; events
              </a>
              , set Account permissions → <span className="text-body-xs-medium">Email addresses</span> to Read-only and
              save. Without it the login can&apos;t read the member&apos;s verified email.
            </div>
          )}
          <GithubOrganizationForm config={formattedConfig} usesGithubApp={usesGithubApp} />
          {isLoginEnabled && (
            <ExternalApplicationFeatureRow
              size="sm"
              title="Refresh user details on sign in"
              description="Update each member's name and avatar from their GitHub account every time they log in."
              toggle={{
                checked: isSyncEnabled,
                disabled: isSubmitting,
                onCheckedChange: (checked) =>
                  void setConfig("ENABLE_GITHUB_SYNC", checked, "Refresh user details on sign in"),
              }}
            />
          )}
        </div>
      )}
    </ExternalApplicationFeatureRow>
  );
});
