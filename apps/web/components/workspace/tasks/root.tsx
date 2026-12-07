/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useMemo } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { EIssueLayoutTypes, EIssuesStoreType, WORKSPACE_TASKS_VIEW_ID } from "@plane/types";
// components
import { WorkspaceTasksListLayout } from "@/components/issues/issue-layouts/list/roots/workspace-tasks-root";
import { WorkspaceSpreadsheetRoot } from "@/components/issues/issue-layouts/spreadsheet/roots/workspace-root";
import { IssuePeekOverview } from "@/components/issues/peek-overview";
import { WorkspaceLevelWorkItemFiltersHOC } from "@/components/work-item-filters/filters-hoc/workspace-level";
import { WorkItemFiltersRow } from "@/components/work-item-filters/filters-row";
// hooks
import { useIssues } from "@/hooks/store/use-issues";
import { IssuesStoreContext } from "@/hooks/use-issue-layout-store";
import { useWorkspaceIssueProperties } from "@/hooks/use-workspace-issue-properties";

type Props = {
  workspaceSlug: string;
};

/** Work items from every project of the workspace in one place, grouped by project by default. */
export const WorkspaceTasksRoot = observer(function WorkspaceTasksRoot({ workspaceSlug }: Props) {
  const viewId = WORKSPACE_TASKS_VIEW_ID;
  // store hooks
  const {
    issuesFilter: { filters, fetchFilters, updateFilterExpression },
    issues: { clear, fetchIssues, fetchNextIssues },
  } = useIssues(EIssuesStoreType.GLOBAL);
  // derived values
  const workItemFilters = filters?.[viewId];
  const activeLayout = workItemFilters?.displayFilters?.layout;

  useWorkspaceIssueProperties(workspaceSlug);

  // the list layout fetches its own (grouped) work items; the spreadsheet relies on this page
  const { isLoading } = useSWR(
    `WORKSPACE_TASKS_${workspaceSlug}`,
    async () => {
      clear();
      await fetchFilters(workspaceSlug, viewId);
      if (filters?.[viewId]?.displayFilters?.layout === EIssueLayoutTypes.SPREADSHEET)
        await fetchIssues(workspaceSlug, viewId, "init-loader", { canGroup: false, perPageCount: 100 });
    },
    { revalidateIfStale: false, revalidateOnFocus: false }
  );

  const fetchNextPages = useCallback(() => {
    void fetchNextIssues(workspaceSlug, viewId);
  }, [fetchNextIssues, workspaceSlug, viewId]);

  const initialWorkItemFilters = useMemo(
    () =>
      workItemFilters
        ? {
            displayFilters: workItemFilters.displayFilters,
            displayProperties: workItemFilters.displayProperties,
            kanbanFilters: workItemFilters.kanbanFilters,
            richFilters: workItemFilters.richFilters ?? {},
          }
        : undefined,
    [workItemFilters]
  );

  if (!initialWorkItemFilters) return null;

  return (
    <IssuesStoreContext.Provider value={EIssuesStoreType.GLOBAL}>
      <WorkspaceLevelWorkItemFiltersHOC
        entityId={viewId}
        entityType={EIssuesStoreType.GLOBAL}
        filtersToShowByLayout={ISSUE_DISPLAY_FILTERS_BY_PAGE.workspace_tasks.filters}
        initialWorkItemFilters={initialWorkItemFilters}
        updateFilters={updateFilterExpression.bind(updateFilterExpression, workspaceSlug, viewId)}
        workspaceSlug={workspaceSlug}
      >
        {({ filter: tasksFilter }) => (
          <div className="h-full overflow-hidden bg-surface-1">
            <div className="flex h-full w-full flex-col border-b border-strong">
              {tasksFilter && <WorkItemFiltersRow filter={tasksFilter} />}
              {activeLayout === EIssueLayoutTypes.SPREADSHEET ? (
                <WorkspaceSpreadsheetRoot
                  isDefaultView
                  isLoading={isLoading}
                  toggleLoading={() => {}}
                  workspaceSlug={workspaceSlug}
                  globalViewId={viewId}
                  routeFilters={{}}
                  fetchNextPages={fetchNextPages}
                  globalViewsLoading={false}
                  issuesLoading={isLoading}
                />
              ) : (
                <WorkspaceTasksListLayout workspaceSlug={workspaceSlug} />
              )}
            </div>
            <IssuePeekOverview />
          </div>
        )}
      </WorkspaceLevelWorkItemFiltersHOC>
    </IssuesStoreContext.Provider>
  );
});
