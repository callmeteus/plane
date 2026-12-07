/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { IIssueDisplayProperties, TIssueServiceType } from "@plane/types";
import { EIssueServiceType } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";

/** Property columns of the sub-work item table, in display order. */
export type TSubIssueTableColumn = "priority" | "estimate" | "assignee" | "start_date" | "due_date" | "state";

const COLUMN_WIDTHS: Record<TSubIssueTableColumn, string> = {
  priority: "7.5rem",
  estimate: "6rem",
  assignee: "7.5rem",
  start_date: "8rem",
  due_date: "8rem",
  state: "9.5rem",
};

const COLUMN_LABELS: Record<TSubIssueTableColumn, string> = {
  priority: "common.priority",
  estimate: "common.estimate",
  assignee: "common.assignee",
  start_date: "common.order_by.start_date",
  due_date: "common.order_by.due_date",
  state: "common.state",
};

const ORDERED_COLUMNS: TSubIssueTableColumn[] = ["priority", "estimate", "assignee", "start_date", "due_date", "state"];

/** Width the table needs before it scrolls sideways instead of squeezing the title column. */
export const SUB_ISSUE_TABLE_MIN_WIDTH = "40rem";

/**
 * The table columns follow the "Display" properties of the root work item, so every nesting level lines up.
 * Estimates only get a column when the project uses them.
 */
export const useSubIssueTableColumns = (
  rootIssueId: string,
  projectId: string,
  issueServiceType: TIssueServiceType = EIssueServiceType.ISSUES
) => {
  const {
    subIssues: {
      filters: { getSubIssueFilters },
    },
  } = useIssueDetail(issueServiceType);
  const { areEstimateEnabledByProjectId } = useProjectEstimates();

  const displayProperties: IIssueDisplayProperties = getSubIssueFilters(rootIssueId)?.displayProperties ?? {};
  const columns = ORDERED_COLUMNS.filter((column) =>
    column === "estimate" ? areEstimateEnabledByProjectId(projectId) : !!displayProperties[column]
  );
  // title | property columns | row actions
  const gridTemplateColumns = ["minmax(14rem, 1fr)", ...columns.map((column) => COLUMN_WIDTHS[column]), "2rem"].join(
    " "
  );

  return { columns, gridTemplateColumns, displayProperties };
};

type THeaderProps = {
  rootIssueId: string;
  projectId: string;
  issueServiceType?: TIssueServiceType;
};

export const SubIssuesTableHeader = observer(function SubIssuesTableHeader(props: THeaderProps) {
  const { rootIssueId, projectId, issueServiceType } = props;
  const { t } = useTranslation();
  const { columns, gridTemplateColumns } = useSubIssueTableColumns(rootIssueId, projectId, issueServiceType);

  return (
    <div
      role="row"
      className="grid items-center border-b border-subtle bg-layer-1 text-caption-md-medium text-tertiary"
      style={{ gridTemplateColumns }}
    >
      <span role="columnheader" className="truncate py-2 pl-3">
        {t("common.work_item")}
      </span>
      {columns.map((column) => (
        <span key={column} role="columnheader" className="truncate px-2 py-2">
          {t(COLUMN_LABELS[column])}
        </span>
      ))}
      <span aria-hidden />
    </div>
  );
});

type TProgressProps = {
  parentIssueId: string;
  issueServiceType?: TIssueServiceType;
};

/** Completed share of the direct sub-work items, as a bar with the percentage next to it. */
export const SubIssuesProgressBar = observer(function SubIssuesProgressBar(props: TProgressProps) {
  const { parentIssueId, issueServiceType = EIssueServiceType.ISSUES } = props;
  const { t } = useTranslation();
  const {
    subIssues: { subIssuesByIssueId, stateDistributionByIssueId },
  } = useIssueDetail(issueServiceType);

  const total = subIssuesByIssueId(parentIssueId)?.length ?? 0;
  if (!total) return null;

  const completed = stateDistributionByIssueId(parentIssueId)?.completed?.length ?? 0;
  const percentage = Math.round((completed / total) * 100);

  return (
    <div className="flex items-center gap-3 pb-3">
      <div
        role="progressbar"
        aria-valuenow={percentage}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={t("common.progress")}
        className="h-2 flex-1 overflow-hidden rounded-full bg-layer-3"
      >
        <div
          className={cn(
            "h-full rounded-full transition-all",
            percentage === 100 ? "bg-success-primary" : "bg-accent-primary"
          )}
          style={{ width: `${percentage}%` }}
        />
      </div>
      <span className="shrink-0 text-caption-md-medium text-secondary">
        {t("sub_work_item.progress_done", { progress: percentage })}
      </span>
    </div>
  );
});
