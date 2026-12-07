/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ComponentPropsWithRef } from "react";
import { AddOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";

type Props = ComponentPropsWithRef<"button"> & {
  label: string;
};

/**
 * Body of an empty widget section ("Add sub-work item", "Add relation"). It is used as a menu trigger, so it
 * forwards the ref and every prop to the `<button>`.
 */
export function EmptyWidgetPlaceholder(props: Props) {
  const { label, className, disabled, ...buttonProps } = props;

  return (
    <button
      type="button"
      disabled={disabled}
      {...buttonProps}
      className={cn(
        "flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-body-xs-regular text-placeholder transition-colors hover:bg-layer-1-hover hover:text-tertiary disabled:cursor-not-allowed disabled:hover:bg-transparent",
        className
      )}
    >
      <AddOutline className="size-3.5 shrink-0" />
      {label}
    </button>
  );
}
