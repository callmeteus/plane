/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext } from "react";
// context
import { StoreContext } from "@/lib/store-context";
import type { IWorkspaceIdentityGroupStore } from "@/store/team/workspace-identity-group.store";

export const useWorkspaceIdentityGroup = (): IWorkspaceIdentityGroupStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useWorkspaceIdentityGroup must be used within StoreProvider");
  return context.workspaceIdentityGroup;
};
