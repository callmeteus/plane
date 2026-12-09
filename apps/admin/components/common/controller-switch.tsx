/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";
import type { Control, FieldPath, FieldValues } from "react-hook-form";
import { Controller } from "react-hook-form";
// plane internal packages
import { Switch } from "@makeplane/propel/components/switch";

type Props<T extends FieldValues = FieldValues> = {
  control: Control<T>;
  field: TControllerSwitchFormField<T>;
};

export type TControllerSwitchFormField<T extends FieldValues = FieldValues> = {
  name: FieldPath<T>;
  label: string;
  /** Replaces the default "Refresh user attributes from {label} during sign in" text. */
  text?: string;
  description?: string;
};

export function ControllerSwitch<T extends FieldValues>(props: Props<T>) {
  const {
    control,
    field: { name, label, text, description },
  } = props;
  const labelId = useId();
  const descriptionId = useId();

  return (
    <div className="flex items-center justify-between gap-4 py-1">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span id={labelId} className="text-body-sm-medium text-primary">
          {text ?? `Refresh user attributes from ${label} during sign in`}
        </span>
        {description && (
          <span id={descriptionId} className="text-caption-sm-regular text-tertiary">
            {description}
          </span>
        )}
      </div>
      <div className="shrink-0">
        <Controller
          control={control}
          name={name as FieldPath<T>}
          render={({ field: { value, onChange } }) => {
            const parsedValue = Number.parseInt(typeof value === "string" ? value : String(value ?? "0"), 10);
            const isOn = !Number.isNaN(parsedValue) && parsedValue !== 0;
            return (
              <Switch
                checked={isOn}
                onCheckedChange={() => onChange(isOn ? "0" : "1")}
                size="sm"
                aria-labelledby={labelId}
                aria-describedby={description ? descriptionId : undefined}
              />
            );
          }}
        />
      </div>
    </div>
  );
}
