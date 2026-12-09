/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import type { IFormattedInstanceConfiguration } from "@plane/types";
// helpers
import { formatRequirements } from "@/helpers/external-applications";

export function ExternalLink(props: { href: string; label: string; children: ReactNode }) {
  const { href, label, children } = props;
  return (
    <a href={href} target="_blank" className="text-accent-primary hover:underline" rel="noreferrer" aria-label={label}>
      {children}
    </a>
  );
}

const isSet = (value: string | undefined) => Boolean(value?.trim());

/**
 * Which Google features are on and which saved credentials each one still misses.
 * Login needs the OAuth client id and secret; Drive needs the client id, the API key and the app id.
 */
export function getGoogleFeatureState(config: Partial<IFormattedInstanceConfiguration> | undefined) {
  const hasClientId = isSet(config?.GOOGLE_CLIENT_ID);
  const loginMissing = [!hasClientId && "Client ID", !isSet(config?.GOOGLE_CLIENT_SECRET) && "Client secret"].filter(
    (item): item is string => Boolean(item)
  );
  const driveMissing = [
    !hasClientId && "Client ID",
    !isSet(config?.GOOGLE_DRIVE_API_KEY) && "API key",
    !isSet(config?.GOOGLE_DRIVE_APP_ID) && "App ID",
  ].filter((item): item is string => Boolean(item));

  return {
    isLoginEnabled: config?.IS_GOOGLE_ENABLED === "1",
    isDriveEnabled: config?.IS_GOOGLE_DRIVE_ENABLED === "1",
    loginMissing: formatRequirements(loginMissing),
    driveMissing: formatRequirements(driveMissing),
  };
}
