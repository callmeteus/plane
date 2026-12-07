/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import { DueDateOutline, StartDateOutline } from "@makeplane/propel/icons";
import { DateSelect } from "@plane/blocks/property-select";
import type { TIssue } from "@plane/types";
import { cn, getDate, getIssueDueDateClassName, renderFormattedPayloadDate } from "@plane/utils";
// components
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserProfile } from "@/hooks/store/user";
// local imports
import type { TSubIssueTableColumn } from "./table";

type Props = {
  workspaceSlug: string;
  parentIssueId: string;
  issueId: string;
  canEdit: boolean;
  updateSubIssue: (
    workspaceSlug: string,
    projectId: string,
    parentIssueId: string,
    issueId: string,
    issueData: Partial<TIssue>,
    oldIssue?: Partial<TIssue>
  ) => Promise<void>;
  columns: TSubIssueTableColumn[];
  issue: TIssue;
};

/** One table cell per column of the sub-work item table, each an inline editor for that property. */
export const SubIssuesListItemProperties = observer(function SubIssuesListItemProperties(props: Props) {
  const { workspaceSlug, parentIssueId, issueId, canEdit, updateSubIssue, columns, issue } = props;
  const { t } = useTranslation();
  const { getStateById } = useProjectState();
  const { data: userProfile } = useUserProfile();

  const update = (data: Partial<TIssue>, oldIssue?: Partial<TIssue>) => {
    if (issue.project_id) void updateSubIssue(workspaceSlug, issue.project_id, parentIssueId, issueId, data, oldIssue);
  };

  const stateGroup = getStateById(issue.state_id)?.group;
  const startDate = getDate(issue.start_date);
  const targetDate = getDate(issue.target_date);

  const renderCell = (column: TSubIssueTableColumn) => {
    switch (column) {
      case "priority":
        return (
          <PrioritySelect
            value={issue.priority}
            onChange={(priority) => update({ priority })}
            disabled={!canEdit}
            variant="table-cell"
          />
        );
      case "estimate":
        return issue.project_id ? (
          <EstimateSelect
            value={issue.estimate_point ?? undefined}
            onChange={(estimate_point) => update({ estimate_point })}
            projectId={issue.project_id}
            disabled={!canEdit}
            variant="table-cell"
          />
        ) : null;
      case "assignee":
        return (
          <MemberSelect
            value={issue.assignee_ids ?? []}
            projectId={issue.project_id ?? undefined}
            onChange={(assignee_ids) => update({ assignee_ids })}
            disabled={!canEdit}
            multiple
            placeholder={t("common.assignees")}
            variant="table-cell"
          />
        );
      case "start_date":
        return (
          <DateSelect
            value={startDate ?? null}
            onChange={(date) => update({ start_date: date ? renderFormattedPayloadDate(date) : null })}
            maxDate={targetDate}
            placeholder={t("common.order_by.start_date")}
            icon={<StartDateOutline />}
            clearable
            disabled={!canEdit}
            weekStartsOn={userProfile?.start_of_the_week}
            variant="table-cell"
          />
        );
      case "due_date":
        return (
          <DateSelect
            value={targetDate ?? null}
            onChange={(date) => update({ target_date: date ? renderFormattedPayloadDate(date) : null })}
            minDate={startDate}
            placeholder={t("common.order_by.due_date")}
            icon={<DueDateOutline />}
            clearable
            className={cn(getIssueDueDateClassName(issue.target_date, stateGroup))}
            disabled={!canEdit}
            weekStartsOn={userProfile?.start_of_the_week}
            variant="table-cell"
          />
        );
      case "state":
        return (
          <StateSelect
            value={issue.state_id}
            projectId={issue.project_id ?? undefined}
            onChange={(state_id) => update({ state_id }, { ...issue })}
            disabled={!canEdit}
            variant="table-cell"
          />
        );
    }
  };

  return (
    <>
      {columns.map((column) => (
        <div key={column} role="cell" className="flex h-full min-w-0 items-center overflow-hidden px-1">
          {renderCell(column)}
        </div>
      ))}
    </>
  );
});
