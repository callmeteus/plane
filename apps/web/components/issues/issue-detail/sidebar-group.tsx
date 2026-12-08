/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId, useState } from "react";
import type { ReactNode } from "react";
// plane imports
import { ChevronRightOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";

type Props = {
  label: string;
  children: ReactNode;
  defaultOpen?: boolean;
};

/** A collapsible card of work item properties, like the field panels in Jira's issue view. */
export function IssueDetailSidebarGroup(props: Props) {
  const { label, children, defaultOpen = true } = props;
  // states
  const [isOpen, setIsOpen] = useState(defaultOpen);
  // derived values
  const contentId = useId();

  return (
    <div className="flex flex-col rounded-lg border border-subtle">
      <button
        type="button"
        className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-body-sm-medium text-primary hover:bg-layer-1-hover"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-controls={isOpen ? contentId : undefined}
      >
        <ChevronRightOutline
          className={cn("size-3.5 shrink-0 text-tertiary transition-transform duration-200", {
            "rotate-90": isOpen,
          })}
        />
        <span>{label}</span>
      </button>
      {isOpen && (
        <div id={contentId} className="flex flex-col gap-2 px-3 pt-1 pb-3">
          {children}
        </div>
      )}
    </div>
  );
}
