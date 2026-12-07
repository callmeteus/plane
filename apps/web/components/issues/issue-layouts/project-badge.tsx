/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Logo } from "@plane/blocks/emoji-icon-picker";
import { EIssueLayoutTypes, EIssuesStoreType } from "@plane/types";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { useProject } from "@/hooks/store/use-project";
import { useIssueStoreType } from "@/hooks/use-issue-layout-store";

type Props = {
  projectId: string | null | undefined;
};

/** Names the work item's project in workspace-wide layouts, unless the list is already grouped by project. */
export const WorkItemProjectBadge = observer(function WorkItemProjectBadge({ projectId }: Props) {
  const storeType = useIssueStoreType();
  const { issuesFilter } = useIssues(storeType);
  const { getProjectById } = useProject();

  if (storeType !== EIssuesStoreType.GLOBAL) return null;
  const displayFilters = issuesFilter?.issueFilters?.displayFilters;
  if (displayFilters?.layout === EIssueLayoutTypes.LIST && displayFilters?.group_by === "project") return null;

  const project = getProjectById(projectId);
  if (!project) return null;

  return (
    <span className="flex max-w-40 flex-shrink-0 items-center gap-1 rounded-sm border border-subtle px-1.5 py-0.5 text-caption-sm-medium text-tertiary">
      <span className="grid size-3.5 flex-shrink-0 place-items-center">
        <Logo logo={project.logo_props} size={12} />
      </span>
      <span className="truncate">{project.name}</span>
    </span>
  );
});
