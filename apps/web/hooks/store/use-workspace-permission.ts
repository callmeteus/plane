/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext } from "react";
import { useParams } from "next/navigation";
import type { TWorkspacePermissionKey } from "@plane/types";
// context
import { StoreContext } from "@/lib/store-context";
import type { IWorkspacePermissionStore } from "@/store/team/workspace-permission.store";

/** Workspace navigation items that an admin can restrict to teams, keyed by navigation item key. */
export const NAVIGATION_ITEM_PERMISSIONS: Partial<Record<string, TWorkspacePermissionKey>> = {
  analytics: "view_analytics",
};

/** Workspace settings tabs that an admin can restrict to teams, keyed by settings tab key. */
export const SETTINGS_ITEM_PERMISSIONS: Partial<Record<string, TWorkspacePermissionKey>> = {
  export: "export_data",
};

export const useWorkspacePermission = (): IWorkspacePermissionStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useWorkspacePermission must be used within StoreProvider");
  return context.workspacePermission;
};

/** Whether the current user may perform a workspace action in the workspace of the current route. */
export const useCanPerformWorkspaceAction = (key: TWorkspacePermissionKey): boolean => {
  const { workspaceSlug } = useParams();
  const { canPerform } = useWorkspacePermission();
  return workspaceSlug ? canPerform(workspaceSlug.toString(), key) : false;
};
