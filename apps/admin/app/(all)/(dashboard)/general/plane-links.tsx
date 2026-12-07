/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Switch } from "@makeplane/propel/components/switch";
import { Github } from "@makeplane/propel/icons";
import { setPromiseToast } from "@plane/blocks/toast";
// hooks
import { useInstance } from "@/hooks/store";

/** Instance setting for the "Star us on GitHub" button and the links to Plane's GitHub repository (off by default). */
export const PlaneGithubLinksConfiguration = observer(function PlaneGithubLinksConfiguration() {
  // states
  const [isSubmitting, setIsSubmitting] = useState(false);
  // store
  const { formattedConfig, fetchInstanceConfigurations, fetchInstanceInfo, updateInstanceConfigurations } =
    useInstance();
  // derived values
  const isEnabled = formattedConfig?.SHOW_PLANE_GITHUB_LINKS === "1";

  useSWR("INSTANCE_CONFIGURATIONS", () => fetchInstanceConfigurations());

  const handleToggle = async (checked: boolean) => {
    setIsSubmitting(true);
    const updatePromise = updateInstanceConfigurations({ SHOW_PLANE_GITHUB_LINKS: checked ? "1" : "0" });
    setPromiseToast(updatePromise, {
      loading: "Saving configuration",
      success: { title: "Success", message: () => "Configuration saved successfully" },
      error: { title: "Error", message: () => "Failed to save configuration" },
    });
    try {
      await updatePromise;
      // refresh the instance config so this app's own links follow the new value
      await fetchInstanceInfo();
    } catch (error) {
      console.error(error);
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!formattedConfig) return null;

  return (
    <div className="space-y-6">
      <div className="border-b border-subtle pb-1.5 text-body-md-medium text-primary">Plane project links</div>
      <div className="flex items-center gap-14">
        <div className="flex grow items-center gap-4">
          <div className="shrink-0">
            <div className="flex size-11 items-center justify-center rounded-lg bg-layer-1">
              <Github className="size-5 text-tertiary" />
            </div>
          </div>
          <div className="grow">
            <div className="text-body-sm-medium leading-5 text-primary">
              Show links to Plane&apos;s GitHub repository
            </div>
            <div className="text-body-xs-regular leading-5 text-tertiary">
              Shows the &quot;Star us on GitHub&quot; button and the links to report bugs on Plane&apos;s GitHub to
              everyone on this instance.
            </div>
          </div>
        </div>
        <div className={`shrink-0 ${isSubmitting && "opacity-70"}`}>
          <Switch
            aria-label="Show links to Plane's GitHub repository"
            checked={isEnabled}
            onCheckedChange={(checked) => void handleToggle(checked)}
            size="sm"
            disabled={isSubmitting}
          />
        </div>
      </div>
    </div>
  );
});
