/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";
import type { ReactNode } from "react";
// plane internal packages
import { Icon } from "@makeplane/propel/components/icon";
import { Switch } from "@makeplane/propel/components/switch";
import { WarningCircleOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";

type TFeatureSwitch = {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  // e.g. while a save is in flight
  disabled?: boolean;
};

type Props = {
  title: string;
  description: ReactNode;
  // omitted for features that are not switched on here (see `status`)
  toggle?: TFeatureSwitch;
  // why the feature can't be turned on yet, e.g. "Requires Client secret."; blocks turning it on, never off
  missingRequirements?: string;
  // shown instead of a switch, e.g. a badge
  status?: ReactNode;
  // settings of the feature, e.g. a sub-option shown while it is on
  children?: ReactNode;
  size?: "md" | "sm";
};

/** One feature of an external application: a labeled switch, a one-line description and what it still needs. */
export function ExternalApplicationFeatureRow(props: Props) {
  const { title, description, toggle, missingRequirements, status, children, size = "md" } = props;
  // ids
  const labelId = useId();
  const descriptionId = useId();
  const requirementsId = useId();
  // a feature that is already on can always be turned off, even if a requirement went missing since
  const isBlocked = Boolean(missingRequirements) && !toggle?.checked;

  return (
    <div
      className={cn("flex flex-col gap-4", { "rounded-lg border border-subtle bg-layer-2 px-4 py-3": size === "md" })}
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 space-y-1">
          <div
            id={labelId}
            className={cn("text-primary", {
              "text-body-sm-medium": size === "md",
              "text-body-xs-medium": size === "sm",
            })}
          >
            {title}
          </div>
          <div id={descriptionId} className="text-body-xs-regular text-tertiary">
            {description}
          </div>
          {missingRequirements && (
            <div id={requirementsId} className="flex items-start gap-1.5 pt-1 text-body-xs-regular text-secondary">
              <Icon icon={WarningCircleOutline} tint="tertiary" />
              <span>{missingRequirements}</span>
            </div>
          )}
        </div>
        <div className="flex shrink-0 items-center pt-0.5">
          {toggle ? (
            <Switch
              checked={toggle.checked}
              onCheckedChange={toggle.onCheckedChange}
              size="sm"
              aria-labelledby={labelId}
              aria-describedby={missingRequirements ? `${descriptionId} ${requirementsId}` : descriptionId}
              disabled={toggle.disabled || isBlocked}
            />
          ) : (
            status
          )}
        </div>
      </div>
      {children}
    </div>
  );
}
