/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext } from "react";
import { useParams, usePathname } from "next/navigation";
import { EIssuesStoreType } from "@plane/types";
import { useIssues } from "./store/use-issues";

export const IssuesStoreContext = createContext<EIssuesStoreType | undefined>(undefined);

/**
 * Whether the pathname is the given page of the project, e.g. its work items list ("issues") or its Backlog ("backlog")
 */
export const isProjectPagePath = (
  pathname: string | null | undefined,
  projectId: string,
  page: "issues" | "backlog"
): boolean => !!pathname && pathname.replace(/\/+$/, "").endsWith(`/projects/${projectId}/${page}`);

export const useIssueStoreType = () => {
  const storeType = useContext(IssuesStoreContext);
  const { globalViewId, viewId, projectId, cycleId, moduleId, userId, epicId, teamspaceId } = useParams();
  const pathname = usePathname();

  // If store type exists in context, use that store type
  if (storeType) return storeType;

  // else check the router params to determine the issue store
  if (globalViewId) return EIssuesStoreType.GLOBAL;

  if (userId) return EIssuesStoreType.PROFILE;

  if (teamspaceId && viewId) return EIssuesStoreType.TEAM_VIEW;

  if (teamspaceId && projectId) return EIssuesStoreType.TEAM_PROJECT_WORK_ITEMS;

  if (viewId) return EIssuesStoreType.PROJECT_VIEW;

  if (cycleId) return EIssuesStoreType.CYCLE;

  if (moduleId) return EIssuesStoreType.MODULE;

  if (epicId) return EIssuesStoreType.EPIC;

  // the project Backlog page has no route param of its own
  if (projectId && isProjectPagePath(pathname, projectId.toString(), "backlog")) return EIssuesStoreType.BACKLOG;

  if (projectId) return EIssuesStoreType.PROJECT;

  if (teamspaceId) return EIssuesStoreType.TEAM;

  return EIssuesStoreType.PROJECT;
};

export const useIssuesStore = () => {
  const storeType = useIssueStoreType();

  return useIssues(storeType);
};
