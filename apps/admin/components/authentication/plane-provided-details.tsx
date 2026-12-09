/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { MonitorOutline } from "@makeplane/propel/icons";
// components
import type { TCopyField } from "@/components/common/copy-field";
import { CopyField } from "@/components/common/copy-field";

type Props = {
  providerName: string;
  serviceDetails: TCopyField[];
  // providers with web-only URLs list them separately under a "Web" heading
  webServiceDetails?: TCopyField[];
};

/** Read-only URLs Plane generates for the provider's console (origins, callback URIs), each with a copy button. */
export function PlaneProvidedDetails(props: Props) {
  const { providerName, serviceDetails, webServiceDetails } = props;

  return (
    <div className="flex flex-col gap-y-6">
      <div className="text-h6-medium text-primary">Plane-provided details for {providerName}</div>
      <div className="flex flex-col gap-y-4">
        {serviceDetails.length > 0 && (
          <div className="flex flex-col gap-y-4 rounded-lg bg-layer-1 px-6 py-4">
            {serviceDetails.map((field) => (
              <CopyField key={field.key} label={field.label} url={field.url} description={field.description} />
            ))}
          </div>
        )}
        {webServiceDetails && webServiceDetails.length > 0 && (
          <div className="flex flex-col overflow-hidden rounded-lg">
            <div className="flex items-center gap-x-2 bg-layer-3 px-6 py-3 text-caption-sm-medium text-secondary uppercase">
              <MonitorOutline className="size-3.5" />
              Web
            </div>
            <div className="flex flex-col gap-y-4 bg-layer-1 px-6 py-4">
              {webServiceDetails.map((field) => (
                <CopyField key={field.key} label={field.label} url={field.url} description={field.description} />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
