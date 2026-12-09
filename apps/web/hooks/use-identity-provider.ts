/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// hooks
import { useInstance } from "@/hooks/store/use-instance";

/** Whether sign in with the instance's OIDC provider is on, and the name it is shown with (e.g. "Authentik"). */
export const useIdentityProvider = (): { isEnabled: boolean; name: string } => {
  const { config } = useInstance();
  return {
    isEnabled: !!config?.is_oidc_enabled,
    name: config?.oidc_provider_name?.trim() || "OIDC",
  };
};
