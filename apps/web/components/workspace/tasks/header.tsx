/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { observer } from "mobx-react";
// plane imports
import { EIssueFilterType, ISSUE_DISPLAY_FILTERS_BY_PAGE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Badge } from "@makeplane/propel/components/badge";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { WorkItemsOutline } from "@makeplane/propel/icons";
import type { IIssueDisplayFilterOptions, IIssueDisplayProperties } from "@plane/types";
import { EIssueLayoutTypes, EIssuesStoreType, WORKSPACE_TASKS_VIEW_ID } from "@plane/types";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
import { Header } from "@plane/blocks/layout";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { DisplayFiltersSelection, FiltersDropdown, LayoutSelection } from "@/components/issues/issue-layouts/filters";
import { WorkItemFiltersToggle } from "@/components/work-item-filters/filters-toggle";
// hooks
import { useIssues } from "@/hooks/store/use-issues";

const TASKS_LAYOUTS = [EIssueLayoutTypes.LIST, EIssueLayoutTypes.SPREADSHEET];

type Props = {
  workspaceSlug: string;
};

export const WorkspaceTasksHeader = observer(function WorkspaceTasksHeader({ workspaceSlug }: Props) {
  const viewId = WORKSPACE_TASKS_VIEW_ID;
  const { t } = useTranslation();
  // store hooks
  const {
    issues: { getGroupIssueCount },
    issuesFilter: { filters, updateFilters },
  } = useIssues(EIssuesStoreType.GLOBAL);
  // derived values
  const issueFilters = filters[viewId];
  const activeLayout = issueFilters?.displayFilters?.layout ?? EIssueLayoutTypes.LIST;
  const layoutDisplayFiltersOptions = ISSUE_DISPLAY_FILTERS_BY_PAGE.workspace_tasks.layoutOptions[activeLayout];
  const workItemsCount = getGroupIssueCount(undefined, undefined, false);

  const handleDisplayFilters = useCallback(
    (updatedDisplayFilter: Partial<IIssueDisplayFilterOptions>) =>
      updateFilters(workspaceSlug, undefined, EIssueFilterType.DISPLAY_FILTERS, updatedDisplayFilter, viewId),
    [workspaceSlug, updateFilters, viewId]
  );

  const handleDisplayProperties = useCallback(
    (property: Partial<IIssueDisplayProperties>) =>
      updateFilters(workspaceSlug, undefined, EIssueFilterType.DISPLAY_PROPERTIES, property, viewId),
    [workspaceSlug, updateFilters, viewId]
  );

  return (
    <Header>
      <Header.LeftItem>
        <Breadcrumbs>
          <Breadcrumbs.Item
            component={
              <BreadcrumbLink
                label={t("workspace_tasks.label")}
                icon={<WorkItemsOutline className="h-4 w-4 text-tertiary" />}
              />
            }
            isLast
          />
        </Breadcrumbs>
        {workItemsCount && workItemsCount > 0 ? (
          <Tooltip label={`${workItemsCount} ${t("issue.label", { count: workItemsCount })}`} side="bottom">
            <Badge variant="brand" size="xs" label={String(workItemsCount)} />
          </Tooltip>
        ) : null}
      </Header.LeftItem>

      <Header.RightItem className="items-center">
        <WorkItemFiltersToggle entityType={EIssuesStoreType.GLOBAL} entityId={viewId} />
        <LayoutSelection
          layouts={TASKS_LAYOUTS}
          onChange={(layout) => handleDisplayFilters({ layout })}
          selectedLayout={activeLayout}
        />
        {layoutDisplayFiltersOptions && (
          <FiltersDropdown title={t("common.display")} placement="bottom-end">
            <DisplayFiltersSelection
              layoutDisplayFiltersOptions={layoutDisplayFiltersOptions}
              displayFilters={issueFilters?.displayFilters ?? {}}
              handleDisplayFiltersUpdate={handleDisplayFilters}
              displayProperties={issueFilters?.displayProperties ?? {}}
              handleDisplayPropertiesUpdate={handleDisplayProperties}
            />
          </FiltersDropdown>
        )}
      </Header.RightItem>
    </Header>
  );
});
