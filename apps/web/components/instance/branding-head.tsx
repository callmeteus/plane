/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
// plane imports
import { getBrandedTitle, getBrandingHeadData, installBrandingHead, resolveBranding } from "@plane/utils";
// hooks
import { useInstance } from "@/hooks/store/use-instance";

/**
 * Applies the instance branding to the document head (title, favicon, home-screen icon) once the instance config
 * is loaded. The inline script in app/root.tsx already applied the cached branding before the app started.
 */
export const InstanceBrandingHead = observer(function InstanceBrandingHead() {
  const { config } = useInstance();
  const branding = config ? getBrandingHeadData(resolveBranding(config.branding)) : undefined;
  const brandingKey = branding ? JSON.stringify(branding) : undefined;

  useEffect(() => {
    if (!brandingKey) return;
    installBrandingHead(getBrandedTitle).apply(JSON.parse(brandingKey));
  }, [brandingKey]);

  return null;
});
