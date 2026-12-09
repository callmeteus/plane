/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";
import { Controller, useWatch } from "react-hook-form";
import type { Control, FieldErrors } from "react-hook-form";
// plane internal packages
import { Switch } from "@makeplane/propel/components/switch";
import type { TInstanceGoogleAuthenticationConfigurationKeys } from "@plane/types";
// components
import { CodeBlock } from "@/components/common/code-block";
import { ControllerInput } from "@/components/common/controller-input";

type GoogleConfigFormValues = Record<TInstanceGoogleAuthenticationConfigurationKeys, string>;

type Props = {
  control: Control<GoogleConfigFormValues>;
  errors: FieldErrors<GoogleConfigFormValues>;
};

function ExternalLink(props: { href: string; label: string; children: React.ReactNode }) {
  const { href, label, children } = props;
  return (
    <a href={href} target="_blank" className="text-accent-primary hover:underline" rel="noreferrer" aria-label={label}>
      {children}
    </a>
  );
}

/**
 * Google Drive settings on the Google page. They are saved with the login settings but switched on separately: Drive
 * only needs the OAuth client ID above, so it also works while Google login is off.
 */
export function GoogleDriveSection(props: Props) {
  const { control, errors } = props;
  const switchLabelId = useId();
  const isDriveEnabled = useWatch({ control, name: "IS_GOOGLE_DRIVE_ENABLED" }) === "1";

  return (
    <div className="mt-4 flex flex-col gap-y-4 border-t border-subtle pt-6">
      <div className="flex flex-col gap-1">
        <div className="text-h6-medium text-primary">Google Drive</div>
        <p className="text-body-xs-regular text-tertiary">
          Members pick files from their Google Drive and attach them to work items as links with a preview. The files
          stay in Drive. This is separate from Google login: it uses the Client ID above, so it also works while Google
          login is off.
        </p>
      </div>
      <div className="flex items-center justify-between gap-4 py-1">
        <span id={switchLabelId} className="min-w-0 text-body-sm-medium text-primary">
          Let members attach files from Google Drive
        </span>
        <div className="shrink-0">
          <Controller
            control={control}
            name="IS_GOOGLE_DRIVE_ENABLED"
            render={({ field: { value, onChange } }) => (
              <Switch
                checked={value === "1"}
                onCheckedChange={(checked) => onChange(checked ? "1" : "0")}
                size="sm"
                aria-labelledby={switchLabelId}
              />
            )}
          />
        </div>
      </div>
      <ControllerInput
        control={control}
        type="text"
        name="GOOGLE_DRIVE_API_KEY"
        label="API key"
        description={
          <>
            Create an API key in the same Google Cloud project and restrict it to the Google Picker API and to this
            site&apos;s HTTP referrer.{" "}
            <ExternalLink href="https://console.cloud.google.com/apis/credentials" label="Google Cloud API keys">
              Create an API key
            </ExternalLink>
          </>
        }
        placeholder="AIzaSyD-9tSrke72PouQMnMX-a7eZSW0jkFMBWY"
        error={Boolean(errors.GOOGLE_DRIVE_API_KEY)}
        required={isDriveEnabled}
      />
      <ControllerInput
        control={control}
        type="text"
        name="GOOGLE_DRIVE_APP_ID"
        label="App ID (project number)"
        description={
          <>
            The project number of that Google Cloud project, shown under Project info on its dashboard.{" "}
            <ExternalLink href="https://console.cloud.google.com/home/dashboard" label="Google Cloud project dashboard">
              Open the dashboard
            </ExternalLink>
          </>
        }
        placeholder="840195096245"
        error={Boolean(errors.GOOGLE_DRIVE_APP_ID)}
        required={isDriveEnabled}
      />
      <div className="flex flex-col gap-1 rounded-lg bg-layer-1 px-4 py-3 text-body-xs-regular text-secondary">
        <span className="text-body-xs-medium text-primary">Set up in the same Google Cloud project</span>
        <ol className="list-decimal space-y-1 pl-4">
          <li>
            Enable the{" "}
            <ExternalLink
              href="https://console.cloud.google.com/apis/library/picker.googleapis.com"
              label="Google Picker API in the Google Cloud API library"
            >
              Google Picker API
            </ExternalLink>{" "}
            and the{" "}
            <ExternalLink
              href="https://console.cloud.google.com/apis/library/drive.googleapis.com"
              label="Google Drive API in the Google Cloud API library"
            >
              Google Drive API
            </ExternalLink>
            .
          </li>
          <li>Create the API key above, restricted to the Google Picker API and to this site&apos;s HTTP referrer.</li>
          <li>
            Add the <CodeBlock darkerShade>Web app origin</CodeBlock> from the right to the OAuth client&apos;s{" "}
            <CodeBlock darkerShade>Authorized JavaScript origins</CodeBlock>.
          </li>
        </ol>
      </div>
    </div>
  );
}
