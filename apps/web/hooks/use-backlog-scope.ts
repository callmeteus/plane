/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useParams, usePathname } from "next/navigation";
// plane imports
import { EIssuesStoreType } from "@plane/types";
import type { TBacklogScope } from "@plane/utils";
import { getBacklogScopeForStoreType } from "@plane/utils";
// hooks
import { useProject } from "./store/use-project";
import { isProjectPagePath, useIssueStoreType } from "./use-issue-layout-store";

/**
 * The backlog scope of the work item list in context: the Backlog page, or the work items list
 * while the project has the backlog view on. Undefined for every other list.
 */
export const useBacklogScope = (): TBacklogScope | undefined => {
  const storeType = useIssueStoreType();
  const { projectId } = useParams();
  const { getPartialProjectById } = useProject();
  if (!projectId) return undefined;
  return getBacklogScopeForStoreType(storeType, getPartialProjectById(projectId.toString()));
};

/**
 * The backlog scope of the page the user is on, for work items created outside a list (the global create modal):
 * only the Backlog page and the work items list have one, every other project page keeps the project defaults.
 */
export const usePageBacklogScope = (): TBacklogScope | undefined => {
  const storeType = useIssueStoreType();
  const pathname = usePathname();
  const { projectId } = useParams();
  const { getPartialProjectById } = useProject();
  if (!projectId) return undefined;
  const isOnScopedPage =
    storeType === EIssuesStoreType.BACKLOG ||
    (storeType === EIssuesStoreType.PROJECT && isProjectPagePath(pathname, projectId.toString(), "issues"));
  return isOnScopedPage
    ? getBacklogScopeForStoreType(storeType, getPartialProjectById(projectId.toString()))
    : undefined;
};
