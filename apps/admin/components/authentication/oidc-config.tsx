/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
// icons
import { PreferencesOutline } from "@makeplane/propel/icons";
// plane internal packages
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { Switch } from "@makeplane/propel/components/switch";
import type { TInstanceAuthenticationMethodKeys } from "@plane/types";
// hooks
import { useInstance } from "@/hooks/store";

type Props = {
  disabled: boolean;
  updateConfig: (key: TInstanceAuthenticationMethodKeys, value: string) => void;
};

export const OidcConfiguration = observer(function OidcConfiguration(props: Props) {
  const { disabled, updateConfig } = props;
  // store
  const { formattedConfig } = useInstance();
  // derived values
  const OidcConfig = formattedConfig?.IS_OIDC_ENABLED ?? "";
  const isOidcEnabled = Boolean(parseInt(OidcConfig));
  const OidcConfigured =
    !!formattedConfig?.OIDC_ISSUER_URL && !!formattedConfig?.OIDC_CLIENT_ID && !!formattedConfig?.OIDC_CLIENT_SECRET;

  return (
    <>
      {OidcConfigured ? (
        <div className="flex items-center gap-4">
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            nativeButton={false}
            render={<Link href="/authentication/oidc" />}
            icon={<Icon icon={PreferencesOutline} tint="tertiary" />}
            label="Configure"
          />
          <Switch
            checked={isOidcEnabled}
            onCheckedChange={() => {
              updateConfig("IS_OIDC_ENABLED", isOidcEnabled ? "0" : "1");
            }}
            size="sm"
            aria-label="Enable OIDC"
            disabled={disabled}
          />
        </div>
      ) : (
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          nativeButton={false}
          render={<Link href="/authentication/oidc" />}
          icon={<Icon icon={PreferencesOutline} tint="tertiary" />}
          label="Configure"
        />
      )}
    </>
  );
});
