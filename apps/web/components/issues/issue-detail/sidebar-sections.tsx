/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import {
  AssigneeOutline,
  CyclesOutline,
  DueDateOutline,
  EstimateOutline,
  IntegrationsOutline,
  LabelsOutline,
  ModuleOutline,
  ParentOutline,
  PriorityOutline,
  StartDateOutline,
  UserOutline,
} from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { DateSelect } from "@plane/blocks/property-select";
import { useTranslation } from "@plane/i18n";
import {
  calculateTimeAgo,
  cn,
  getDate,
  getIssueDueDateClassName,
  renderFormattedDate,
  renderFormattedPayloadDate,
} from "@plane/utils";
// components
import { SidebarPropertyListItem } from "@/components/common/layout/sidebar/property-list-item";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";
import { EstimateSelect } from "@/components/dropdowns/estimate/estimate-select";
import { MemberSelect } from "@/components/dropdowns/member/member-select";
import { PrioritySelect } from "@/components/dropdowns/priority/priority-select";
import { StateSelect } from "@/components/dropdowns/state/state-select";
import { IssueParentSelectRoot } from "@/components/issues/parent-select-root";
// hooks
import { useProjectEstimates } from "@/hooks/store/estimates";
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserProfile } from "@/hooks/store/user";
// plugins
import { ExternalSourceBadge } from "@/plugins/components/external-source-badge";
// local imports
import { IssueCycleSelect } from "./cycle-select";
import { IssueDevelopmentSection } from "./development/root";
import { IssueLabel } from "./label";
import { IssueModuleSelect } from "./module-select";
import type { TIssueOperations } from "./root";
import { IssueDetailSidebarGroup } from "./sidebar-group";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  issueOperations: TIssueOperations;
  disabled: boolean;
};

const AUDIT_DATE_FORMAT = "MMM d, yyyy h:mma";

const formatAuditDate = (date: string | null | undefined) =>
  date ? renderFormattedDate(new Date(date), AUDIT_DATE_FORMAT) : undefined;

/**
 * Work item properties shared by the detail page sidebar and the peek overview, laid out like Jira:
 * the status on top, a "Details" card with the fields people edit most, an "Information" card, a
 * "Development" card (GitHub branches, commits and pull requests) and the created/updated times at the bottom.
 */
export const IssueDetailSidebarSections = observer(function IssueDetailSidebarSections(props: Props) {
  const { workspaceSlug, projectId, issueId, issueOperations, disabled } = props;
  // hooks
  const { t } = useTranslation();
  const { getProjectById } = useProject();
  const { areEstimateEnabledByProjectId } = useProjectEstimates();
  const {
    issue: { getIssueById },
  } = useIssueDetail();
  const { getUserDetails } = useMember();
  const { getStateById } = useProjectState();
  const { data: userProfile } = useUserProfile();
  // derived values
  const issue = getIssueById(issueId);
  if (!issue) return null;

  const projectDetails = getProjectById(issue.project_id);
  const createdByDetails = getUserDetails(issue.created_by);
  const isIntakeBot = !!createdByDetails?.display_name?.includes("-intake");
  const createdByName = isIntakeBot ? "Plane" : createdByDetails?.display_name;
  const stateDetails = getStateById(issue.state_id);
  const startDate = getDate(issue.start_date) ?? undefined;
  const targetDate = getDate(issue.target_date) ?? undefined;
  const update = (data: Parameters<TIssueOperations["update"]>[3]) =>
    issueOperations.update(workspaceSlug, projectId, issueId, data);

  const timestamps = [
    { key: "created", date: issue.created_at, label: "issue.created_time_ago" },
    { key: "updated", date: issue.updated_at, label: "issue.updated_time_ago" },
    { key: "completed", date: issue.completed_at, label: "issue.completed_time_ago" },
  ].filter((row) => !!row.date);

  return (
    <div className="flex w-full flex-col gap-4">
      {/* Jira-like: the status sits on top of the side panel as a button */}
      <div className={cn("flex", { "opacity-60": disabled })}>
        <StateSelect
          testId="work-item-state-select"
          value={issue.state_id}
          onChange={(state_id) => update({ state_id })}
          projectId={projectId}
          disabled={disabled}
          variant="select-md"
          className="w-fit max-w-full"
          tooltip
        />
      </div>

      <div className={cn("flex flex-col gap-3", { "opacity-60": disabled })}>
        <IssueDetailSidebarGroup label={t("common.details")}>
          <SidebarPropertyListItem icon={AssigneeOutline} label={t("common.assignees")}>
            <MemberSelect
              testId="work-item-assignee-select"
              value={issue.assignee_ids ?? []}
              onChange={(assignee_ids) => update({ assignee_ids })}
              disabled={disabled}
              projectId={projectId}
              placeholder={t("issue.add.assignee")}
              multiple
              variant="select-ghost-md"
              className="h-8 w-full"
              multipleLabel={(count) => t("issue.assignee_count", { count })}
              tooltip={{ heading: t("common.assignees") }}
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={PriorityOutline} label={t("common.priority")}>
            <PrioritySelect
              testId="work-item-priority-select"
              value={issue.priority}
              onChange={(priority) => update({ priority })}
              disabled={disabled}
              variant="select-ghost-md"
              className="h-8 w-full"
              tooltip
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={StartDateOutline} label={t("common.order_by.start_date")}>
            <DateSelect
              testId="work-item-start-date-select"
              placeholder={t("issue.add.start_date")}
              value={startDate ?? null}
              onChange={(date) => update({ start_date: date ? renderFormattedPayloadDate(date) : null })}
              maxDate={targetDate}
              disabled={disabled}
              clearable
              weekStartsOn={userProfile?.start_of_the_week}
              variant="select-ghost-md"
              className="h-8 w-full"
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={DueDateOutline} label={t("common.order_by.due_date")}>
            <DateSelect
              testId="work-item-due-date-select"
              placeholder={t("issue.add.due_date")}
              value={targetDate ?? null}
              onChange={(date) => update({ target_date: date ? renderFormattedPayloadDate(date) : null })}
              minDate={startDate}
              disabled={disabled}
              clearable
              weekStartsOn={userProfile?.start_of_the_week}
              variant="select-ghost-md"
              className={cn("h-8 w-full", getIssueDueDateClassName(issue.target_date, stateDetails?.group))}
            />
          </SidebarPropertyListItem>

          <SidebarPropertyListItem icon={ParentOutline} label={t("common.parent")}>
            <IssueParentSelectRoot
              className="w-full grow"
              workspaceSlug={workspaceSlug}
              projectId={projectId}
              issueId={issueId}
              issueOperations={issueOperations}
              disabled={disabled}
            />
          </SidebarPropertyListItem>

          {projectDetails?.cycle_view && (
            <SidebarPropertyListItem icon={CyclesOutline} label={t("common.cycle")}>
              <IssueCycleSelect
                className="h-8 w-full grow"
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                issueOperations={issueOperations}
                disabled={disabled}
              />
            </SidebarPropertyListItem>
          )}

          {projectDetails?.module_view && (
            <SidebarPropertyListItem icon={ModuleOutline} label={t("common.modules")}>
              <IssueModuleSelect
                className="w-full grow"
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                issueOperations={issueOperations}
                disabled={disabled}
              />
            </SidebarPropertyListItem>
          )}
        </IssueDetailSidebarGroup>

        <IssueDetailSidebarGroup label={t("issue.sidebar.information")}>
          {issue.external_source && (
            <SidebarPropertyListItem icon={IntegrationsOutline} label={t("plugins.source")}>
              <ExternalSourceBadge source={issue.external_source} />
            </SidebarPropertyListItem>
          )}
          {createdByName && (
            <SidebarPropertyListItem icon={UserOutline} label={t("issue.sidebar.reporter")}>
              <div className="flex h-8 min-w-0 items-center gap-2 px-2 text-body-xs-regular text-primary">
                {!isIntakeBot && <ButtonAvatars showTooltip={false} userIds={issue.created_by} />}
                <span className="truncate">{createdByName}</span>
              </div>
            </SidebarPropertyListItem>
          )}

          <SidebarPropertyListItem icon={LabelsOutline} label={t("common.labels")}>
            <IssueLabel workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} disabled={disabled} />
          </SidebarPropertyListItem>

          {projectId && areEstimateEnabledByProjectId(projectId) && (
            <SidebarPropertyListItem icon={EstimateOutline} label={t("common.estimate")}>
              <EstimateSelect
                value={issue.estimate_point ?? undefined}
                onChange={(estimate_point: string | null) => update({ estimate_point })}
                projectId={projectId}
                disabled={disabled}
                variant="select-ghost-md"
                className="h-8"
                placeholder={t("common.none")}
                tooltip
              />
            </SidebarPropertyListItem>
          )}
        </IssueDetailSidebarGroup>
      </div>

      {/* GitHub branches, commits and pull requests that mention the work item */}
      <IssueDevelopmentSection workspaceSlug={workspaceSlug} projectId={projectId} issueId={issueId} />

      {timestamps.length > 0 && (
        <div className="flex flex-col gap-1 px-1 pb-4">
          {timestamps.map((row) => (
            <Tooltip key={row.key} label={formatAuditDate(row.date)}>
              <span className="w-fit text-caption-md-regular text-placeholder">
                {t(row.label, { time: calculateTimeAgo(row.date) })}
              </span>
            </Tooltip>
          ))}
        </div>
      )}
    </div>
  );
});
