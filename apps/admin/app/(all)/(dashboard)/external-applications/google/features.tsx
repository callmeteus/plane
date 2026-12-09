/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// components
import { CodeBlock } from "@/components/common/code-block";
import { ExternalApplicationFeatureRow } from "@/components/external-applications/feature-row";
// hooks
import { useInstance } from "@/hooks/store";
import { useInstanceConfigToggle } from "@/hooks/use-instance-config-toggle";
// local
import { ExternalLink, getGoogleFeatureState } from "./helpers";

function GoogleDriveChecklist() {
  return (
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
        <li>
          Create an API key restricted to the Google Picker API and to this site&apos;s HTTP referrer, and save it with
          the App ID under Credentials.
        </li>
        <li>
          Add the <CodeBlock darkerShade>Web app origin</CodeBlock> from Plane-provided details to the OAuth
          client&apos;s <CodeBlock darkerShade>Authorized JavaScript origins</CodeBlock>.
        </li>
      </ol>
    </div>
  );
}

/** The Google features, each switched on separately; a switch saves right away. */
export const GoogleFeatures = observer(function GoogleFeatures() {
  // store
  const { formattedConfig } = useInstance();
  const { isSubmitting, setConfig } = useInstanceConfigToggle();
  // derived values
  const { isLoginEnabled, isDriveEnabled, loginMissing, driveMissing } = getGoogleFeatureState(formattedConfig);
  const isSyncEnabled = formattedConfig?.ENABLE_GOOGLE_SYNC === "1";

  return (
    <div className="flex flex-col gap-3">
      <ExternalApplicationFeatureRow
        title="Log in with Google"
        description="Members log in or sign up for Plane with their Google accounts."
        missingRequirements={loginMissing}
        toggle={{
          checked: isLoginEnabled,
          disabled: isSubmitting,
          onCheckedChange: (checked) => void setConfig("IS_GOOGLE_ENABLED", checked, "Log in with Google"),
        }}
      >
        {isLoginEnabled && (
          <div className="border-l-2 border-subtle pl-4">
            <ExternalApplicationFeatureRow
              size="sm"
              title="Refresh user details on sign in"
              description="Update each member's name and avatar from their Google account every time they log in."
              toggle={{
                checked: isSyncEnabled,
                disabled: isSubmitting,
                onCheckedChange: (checked) =>
                  void setConfig("ENABLE_GOOGLE_SYNC", checked, "Refresh user details on sign in"),
              }}
            />
          </div>
        )}
      </ExternalApplicationFeatureRow>
      <ExternalApplicationFeatureRow
        title="Attach files from Google Drive"
        description="Members pick files from their Google Drive and attach them to work items as links with a preview. The files stay in Drive. Works with or without Log in with Google."
        missingRequirements={driveMissing}
        toggle={{
          checked: isDriveEnabled,
          disabled: isSubmitting,
          onCheckedChange: (checked) =>
            void setConfig("IS_GOOGLE_DRIVE_ENABLED", checked, "Attach files from Google Drive"),
        }}
      >
        <GoogleDriveChecklist />
      </ExternalApplicationFeatureRow>
    </div>
  );
});
