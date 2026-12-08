/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import { ChevronRightOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { useTranslation } from "@plane/i18n";
import type { TIssueKanbanFilters } from "@plane/types";
import { cn } from "@plane/utils";
// components
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { StateSelect } from "@/components/dropdowns/state/state-select";
import { IssueIdentifier } from "@/components/issues/issue-detail/issue-identifier";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import useIssuePeekOverviewRedirection from "@/hooks/use-issue-peek-overview-redirection";
import { usePlatformOS } from "@/hooks/use-platform-os";

type Props = {
  parentId: string;
  count: number;
  collapsedGroups: TIssueKanbanFilters;
  handleCollapsedGroups: (toggle: "group_by" | "sub_group_by", value: string) => void;
  canEdit: boolean;
};

/**
 * Swimlane header when the board is sub-grouped by parent, like Jira's "group by task": the parent work
 * item as a row (key, title, editable status, assignees, number of children) that collapses its lane.
 */
export const ParentSwimlaneHeader = observer(function ParentSwimlaneHeader(props: Props) {
  const { parentId, count, collapsedGroups, handleCollapsedGroups, canEdit } = props;
  const { workspaceSlug } = useParams();
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
    updateIssue,
  } = useIssueDetail();
  const { getProjectById } = useProject();
  const { handleRedirection } = useIssuePeekOverviewRedirection();
  const { isMobile } = usePlatformOS();

  const parent = getIssueById(parentId);
  const isCollapsed = !!collapsedGroups?.sub_group_by.includes(parentId);
  const project = parent?.project_id ? getProjectById(parent.project_id) : undefined;
  const toggle = () => handleCollapsedGroups("sub_group_by", parentId);

  return (
    <div className="flex min-w-0 items-center gap-2 py-1.5">
      <button
        type="button"
        aria-label={parent?.name ?? t("common.work_item")}
        aria-expanded={!isCollapsed}
        onClick={toggle}
        className="grid size-5 flex-shrink-0 place-items-center rounded-xs text-tertiary hover:bg-layer-1-hover"
      >
        <ChevronRightOutline className={cn("size-3.5 transition-transform", { "rotate-90": !isCollapsed })} />
      </button>

      {parent && project ? (
        <>
          <button
            type="button"
            onClick={() => workspaceSlug && handleRedirection(workspaceSlug.toString(), parent, isMobile)}
            className="flex min-w-0 items-center gap-2 rounded-xs text-left hover:underline"
          >
            <span className="flex-shrink-0">
              <IssueIdentifier
                projectId={project.id}
                issueTypeId={parent.type_id}
                projectIdentifier={project.identifier}
                issueSequenceId={parent.sequence_id}
                size="xs"
                variant="secondary"
              />
            </span>
            <Tooltip label={parent.name} disabled={isMobile}>
              <span className="truncate text-body-xs-medium text-primary">{parent.name}</span>
            </Tooltip>
          </button>

          <div className="flex-shrink-0">
            <StateSelect
              value={parent.state_id}
              projectId={parent.project_id ?? undefined}
              onChange={(state_id) =>
                workspaceSlug &&
                parent.project_id &&
                updateIssue(workspaceSlug.toString(), parent.project_id, parent.id, { state_id })
              }
              disabled={!canEdit}
              variant="pill-sm"
              tooltip
            />
          </div>

          {!!parent.assignee_ids?.length && (
            <span className="flex-shrink-0">
              <ButtonAvatars showTooltip userIds={parent.assignee_ids} />
            </span>
          )}
        </>
      ) : (
        <span className="text-body-xs-regular text-tertiary">{t("common.work_item")}</span>
      )}

      <span className="flex-shrink-0 text-body-xs-medium text-tertiary">{count}</span>
    </div>
  );
});
