/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Outlet, useParams } from "react-router";
import { WORKSPACE_TASKS_VIEW_ID } from "@plane/types";
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { WorkspaceTasksHeader } from "@/components/workspace/tasks/header";
import { GlobalIssuesHeader } from "./header";

export default function GlobalIssuesLayout() {
  const { workspaceSlug, globalViewId } = useParams();

  return (
    <>
      <AppHeader
        header={
          workspaceSlug && globalViewId === WORKSPACE_TASKS_VIEW_ID ? (
            <WorkspaceTasksHeader workspaceSlug={workspaceSlug} />
          ) : (
            <GlobalIssuesHeader />
          )
        }
      />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
