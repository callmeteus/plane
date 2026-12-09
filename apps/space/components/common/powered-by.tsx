/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { WEBSITE_URL } from "@plane/constants";
// assets
import { PlaneLogo } from "@plane/blocks/icons";
// components
import { BrandLogo } from "@/components/common/brand-logo";
// hooks
import { useInstance } from "@/hooks/store/use-instance";
import { useBranding } from "@/hooks/use-branding";

type TPoweredBy = {
  disabled?: boolean;
};

export const PoweredBy = observer(function PoweredBy(props: TPoweredBy) {
  // props
  const { disabled = false } = props;
  // store hooks
  const { config } = useInstance();
  const { name, isCustomName } = useBranding();
  // An instance with its own name points to its own app instead of Plane's website
  const href = isCustomName ? config?.app_base_url || "/" : WEBSITE_URL;

  if (disabled || !href) return null;

  return (
    <a
      href={href}
      className="fixed right-5 bottom-2.5 !z-[999999] flex items-center gap-1 rounded-sm border border-subtle bg-layer-3 px-2 py-1 shadow-raised-100"
      target="_blank"
      rel="noreferrer noopener"
    >
      <BrandLogo variant="mark" className="h-3 max-w-12" fallback={<PlaneLogo className="h-3 w-auto text-primary" />} />
      <div className="text-caption-sm-regular">
        Powered by <span className="font-semibold">{isCustomName ? name : "Plane Publish"}</span>
      </div>
    </a>
  );
});
