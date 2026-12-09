/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useFormState } from "react-hook-form";
// plane internal packages
import { Button } from "@makeplane/propel/components/button";
import type { IFormattedInstanceConfiguration } from "@plane/types";
// components
import { ControllerInput } from "@/components/common/controller-input";
// hooks
import { useOAuthProviderConfigForm } from "@/hooks/use-oauth-provider-config-form";

type GithubOAuthAppFormValues = Record<"GITHUB_CLIENT_ID" | "GITHUB_CLIENT_SECRET", string>;

const OAUTH_APP_SETTINGS_URL = "https://github.com/settings/applications/new";

/**
 * Client id and secret of a GitHub OAuth App, for Log in with GitHub without a GitHub App.
 * Required only while Log in with GitHub is on.
 */
export function GithubOAuthAppForm(props: { config: IFormattedInstanceConfiguration }) {
  const { config } = props;
  const {
    control,
    formState: { errors },
    onSave,
  } = useOAuthProviderConfigForm<GithubOAuthAppFormValues>(
    "GitHub",
    {
      GITHUB_CLIENT_ID: config["GITHUB_CLIENT_ID"] ?? "",
      GITHUB_CLIENT_SECRET: config["GITHUB_CLIENT_SECRET"] ?? "",
    },
    "OAuth App credentials saved."
  );
  const { isDirty, isSubmitting } = useFormState({ control });
  const isLoginEnabled = config.IS_GITHUB_ENABLED === "1";

  return (
    <div className="flex flex-col gap-4">
      <p className="text-body-xs-regular text-tertiary">
        Only powers Log in with GitHub: work item links need the GitHub App. Register an OAuth App in your{" "}
        <a
          href={OAUTH_APP_SETTINGS_URL}
          target="_blank"
          className="text-accent-primary hover:underline"
          rel="noreferrer"
        >
          GitHub developer settings
        </a>{" "}
        with the Plane-provided details, then paste its credentials here.
      </p>
      <ControllerInput
        control={control}
        type="text"
        name="GITHUB_CLIENT_ID"
        label="Client ID"
        placeholder="70a44354520df8bd9bcd"
        error={Boolean(errors.GITHUB_CLIENT_ID)}
        required={isLoginEnabled}
      />
      <ControllerInput
        control={control}
        type="password"
        name="GITHUB_CLIENT_SECRET"
        label="Client secret"
        placeholder="9b0050f94ec1b744e32ce79ea4ffacd40d4119cb"
        error={Boolean(errors.GITHUB_CLIENT_SECRET)}
        required={isLoginEnabled}
      />
      <div>
        <Button
          variant="primary"
          size="md"
          stretch="auto"
          onClick={(e) => void onSave(e)}
          loading={isSubmitting}
          disabled={!isDirty}
          label={isSubmitting ? "Saving" : "Save changes"}
        />
      </div>
    </div>
  );
}
