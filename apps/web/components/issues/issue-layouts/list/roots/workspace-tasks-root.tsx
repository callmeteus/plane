/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { observer } from "mobx-react";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { WORKSPACE_TASKS_VIEW_ID } from "@plane/types";
// hooks
import { useUserPermissions } from "@/hooks/store/user";
// local imports
import { AllIssueQuickActions } from "../../quick-action-dropdowns";
import { BaseListRoot } from "../base-list-root";

type Props = {
  workspaceSlug: string;
};

export const WorkspaceTasksListLayout = observer(function WorkspaceTasksListLayout({ workspaceSlug }: Props) {
  const { allowPermissions } = useUserPermissions();

  const canEditPropertiesBasedOnProject = useCallback(
    (projectId: string) =>
      allowPermissions(
        [EUserPermissions.ADMIN, EUserPermissions.MEMBER],
        EUserPermissionsLevel.PROJECT,
        workspaceSlug,
        projectId
      ),
    [allowPermissions, workspaceSlug]
  );

  return (
    <BaseListRoot
      QuickActions={AllIssueQuickActions}
      canEditPropertiesBasedOnProject={canEditPropertiesBasedOnProject}
      viewId={WORKSPACE_TASKS_VIEW_ID}
    />
  );
});
