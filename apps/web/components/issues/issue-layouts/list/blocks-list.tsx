/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { MutableRefObject } from "react";
// components
import type { TIssue, IIssueDisplayProperties, TIssueMap, TGroupedIssues } from "@plane/types";
// hooks
import type { TSelectionHelper } from "@/hooks/use-multiple-select";
// types
import { MAX_NESTING_LEVEL } from "../utils";
import { IssueBlockRoot } from "./block-root";
import type { TRenderQuickActions } from "./list-view-types";

interface Props {
  issueIds: TGroupedIssues | any;
  issuesMap: TIssueMap;
  groupId: string;
  canEditProperties: (projectId: string | undefined) => boolean;
  updateIssue: ((projectId: string | null, issueId: string, data: Partial<TIssue>) => Promise<void>) | undefined;
  quickActions: TRenderQuickActions;
  displayProperties: IIssueDisplayProperties | undefined;
  containerRef: MutableRefObject<HTMLDivElement | null>;
  isDragAllowed: boolean;
  canDropOverIssue: boolean;
  selectionHelpers: TSelectionHelper;
  isEpic?: boolean;
  /** Every work item listed in the layout: a child whose parent is listed shows nested under it instead. */
  listedIssueIds?: Set<string>;
  /** Expand work items with children on their own (the "Show hierarchy" display option). */
  autoExpandSubIssues?: boolean;
}

/**
 * How a listed work item is placed in the hierarchy: its top-level ancestor among the listed work items and how
 * many levels below it the item sits (0 for a top-level row). Only levels up to MAX_NESTING_LEVEL render nested,
 * so deeper work items stay top-level rows instead of disappearing.
 */
export const getListedHierarchy = (
  issueId: string,
  issuesMap: TIssueMap,
  listedIssueIds: Set<string> | undefined
): { rootId: string; depth: number } => {
  let rootId = issueId;
  let depth = 0;
  while (depth <= MAX_NESTING_LEVEL) {
    const parentId = issuesMap[rootId]?.parent_id;
    if (!parentId || !listedIssueIds?.has(parentId)) break;
    rootId = parentId;
    depth++;
  }
  return depth > MAX_NESTING_LEVEL ? { rootId: issueId, depth: 0 } : { rootId, depth };
};

export function IssueBlocksList(props: Props) {
  const {
    issueIds,
    issuesMap,
    groupId,
    updateIssue,
    quickActions,
    displayProperties,
    canEditProperties,
    containerRef,
    selectionHelpers,
    isDragAllowed,
    canDropOverIssue,
    isEpic = false,
    listedIssueIds,
    autoExpandSubIssues = false,
  } = props;

  // the parent renders its children nested (see IssueBlockRoot), so don't repeat them as top-level rows
  const topLevelIssueIds: string[] = (issueIds ?? []).filter(
    (issueId: string) => isEpic || getListedHierarchy(issueId, issuesMap, listedIssueIds).depth === 0
  );

  return (
    <div className="relative h-full w-full">
      {topLevelIssueIds.length > 0 &&
        topLevelIssueIds.map((issueId: string, index: number) => (
          <IssueBlockRoot
            key={issueId}
            issueId={issueId}
            issuesMap={issuesMap}
            updateIssue={updateIssue}
            quickActions={quickActions}
            canEditProperties={canEditProperties}
            displayProperties={displayProperties}
            nestingLevel={0}
            spacingLeft={0}
            containerRef={containerRef}
            selectionHelpers={selectionHelpers}
            groupId={groupId}
            isLastChild={index === topLevelIssueIds.length - 1}
            isDragAllowed={isDragAllowed}
            canDropOverIssue={canDropOverIssue}
            isEpic={isEpic}
            autoExpandSubIssues={autoExpandSubIssues}
          />
        ))}
    </div>
  );
}
