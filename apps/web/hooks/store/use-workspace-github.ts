/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useContext } from "react";
// context
import { StoreContext } from "@/lib/store-context";
import type { IWorkspaceGitHubStore } from "@/store/workspace/workspace-github.store";

export const useWorkspaceGitHub = (): IWorkspaceGitHubStore => {
  const context = useContext(StoreContext);
  if (context === undefined) throw new Error("useWorkspaceGitHub must be used within StoreProvider");
  return context.workspaceGitHub;
};
