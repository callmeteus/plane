/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
// plane imports
import { cn } from "@plane/utils";
// hooks
import { useBranding } from "@/hooks/use-branding";

type TBrandLogoProps = {
  /** Shown when the instance has no logo of its own: the Plane logo. */
  fallback: ReactNode;
  /** Sizing for the brand logo image (height and max width); it keeps its aspect ratio. */
  className?: string;
  /**
   * "auto" follows the theme; "dark" always uses the logo for dark backgrounds (e.g. on a colored panel); "mark"
   * replaces the square Plane icon: the app icon, else the favicon, else the logo.
   */
  variant?: "auto" | "dark" | "mark";
};

/** The instance's logo from God Mode → Branding, or the Plane logo when none is set. */
export const BrandLogo = observer(function BrandLogo(props: TBrandLogoProps) {
  const { fallback, className, variant = "auto" } = props;
  const { name, logoUrl, logoDarkUrl, logoLightUrl, appIconUrl, faviconUrl } = useBranding();
  let src = logoUrl;
  if (variant === "dark") src = logoDarkUrl ?? logoLightUrl;
  if (variant === "mark") src = appIconUrl ?? faviconUrl ?? logoUrl;

  if (!src) return <>{fallback}</>;

  return <img src={src} alt={name} className={cn("w-auto object-contain", className)} />;
});
