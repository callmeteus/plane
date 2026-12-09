/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
// components
import { PageWrapper } from "@/components/common/page-wrapper";
// hooks
import { useInstance } from "@/hooks/store";
// local imports
import { BrandingNameForm } from "./name-form";
import { BrandingImageCard } from "./image-card";
import { BRANDING_IMAGE_SLOTS } from "./helpers";
// types
import type { Route } from "./+types/page";

function BrandingPage() {
  const { formattedConfig, fetchInstanceConfigurations } = useInstance();

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  return (
    <PageWrapper
      header={{
        title: "Branding",
        description:
          "Name this instance and replace the Plane logo and icons. The web app, Plane Publish and God Mode use them in titles, sign-in pages and browser tabs.",
      }}
    >
      <div className="space-y-10">
        {formattedConfig && (
          <BrandingNameForm
            name={formattedConfig.BRAND_NAME ?? "Plane"}
            tagline={formattedConfig.BRAND_TAGLINE ?? ""}
          />
        )}
        <div className="space-y-4">
          <div className="border-b border-subtle pb-1.5">
            <div className="text-body-md-medium text-primary">Logos and icons</div>
            <div className="text-body-xs-regular text-tertiary">
              Images up to 1 MB. Removing one brings back the Plane default. SVG is not supported: the file storage
              serves SVG as a download, never as an image, because SVG files can run scripts.
            </div>
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {BRANDING_IMAGE_SLOTS.map((slot) => (
              <BrandingImageCard key={slot.slot} definition={slot} />
            ))}
          </div>
        </div>
      </div>
    </PageWrapper>
  );
}

export const meta: Route.MetaFunction = () => [{ title: "Branding - God Mode" }];

export default observer(BrandingPage);
