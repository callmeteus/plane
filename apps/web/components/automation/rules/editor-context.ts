/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { createContext, useContext } from "react";
import type { TAutomationScope } from "@plane/types";

export type TAutomationEditorContext = {
  workspaceSlug: string;
  scope: TAutomationScope;
  /**
   * Project whose states, labels, cycles and modules the pickers offer: the rule's project, or the
   * single project a workspace rule is limited to. Unset for workspace rules spanning projects.
   */
  pickerProjectId: string | undefined;
  disabled: boolean;
  /** "work_item.key"… (without braces) */
  smartValues: string[];
  /** "owner/repo" of the workspace's GitHub installation */
  repositories: string[];
};

export const AutomationEditorContext = createContext<TAutomationEditorContext>({
  workspaceSlug: "",
  scope: "project",
  pickerProjectId: undefined,
  disabled: false,
  smartValues: [],
  repositories: [],
});

export const useAutomationEditor = () => useContext(AutomationEditorContext);
