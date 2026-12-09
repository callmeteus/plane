/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTheme } from "next-themes";
// plane imports
import { getBrandLogoUrl, resolveBranding } from "@plane/utils";
import type { TResolvedBranding } from "@plane/utils";
// hooks
import { useInstance } from "@/hooks/store/use-instance";

export type TBranding = TResolvedBranding & {
  /** Brand logo for the current theme; undefined means "show the Plane logo". */
  logoUrl: string | undefined;
};

/**
 * Instance branding (God Mode → Branding) with defaults applied. Read it inside an observer component so it follows
 * changes to the instance config.
 */
export const useBranding = (): TBranding => {
  const { config } = useInstance();
  const { resolvedTheme } = useTheme();
  const branding = resolveBranding(config?.branding);
  return { ...branding, logoUrl: getBrandLogoUrl(branding, resolvedTheme) };
};
