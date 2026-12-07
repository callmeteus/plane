/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { PriorityIcon, StateGroupIcon } from "@plane/blocks/icons";
import { Icon } from "@makeplane/propel/components/icon";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { CalendarOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { THomeWidgetProps, TMyWorkItem } from "@plane/types";
import { EIssueServiceType } from "@plane/types";
import { cn, generateWorkItemLink, getIssueDueDateClassName, renderFormattedDate } from "@plane/utils";
// components
import { CountChip } from "@/components/common/count-chip";
import { ListItem } from "@/components/core/list";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useUser } from "@/hooks/store/user";
// services
import { WorkspaceService } from "@/services/workspace.service";
// local imports
import { EWidgetKeys, WidgetLoader } from "../loaders";

const workspaceService = new WorkspaceService();

type TMyWorkItemRowProps = {
  item: TMyWorkItem;
  parentRef: React.RefObject<HTMLDivElement | null>;
  workspaceSlug: string;
};

const MyWorkItemRow = observer(function MyWorkItemRow(props: TMyWorkItemRowProps) {
  const { item, parentRef, workspaceSlug } = props;
  // hooks
  const { setPeekIssue } = useIssueDetail();
  const { setPeekIssue: setPeekEpic } = useIssueDetail(EIssueServiceType.EPICS);
  const { t } = useTranslation();
  // derived values
  const isEpic = !!item.is_epic;
  const workItemLink = generateWorkItemLink({
    workspaceSlug,
    projectId: item.project_id,
    issueId: item.id,
    projectIdentifier: item.project_identifier,
    sequenceId: item.sequence_id,
    isEpic,
  });

  const handlePeekOverview = (e: React.MouseEvent<HTMLAnchorElement>) => {
    e.preventDefault();
    e.stopPropagation();
    const peekDetails = { workspaceSlug, projectId: item.project_id, issueId: item.id };
    if (isEpic) setPeekEpic(peekDetails);
    else setPeekIssue(peekDetails);
  };

  return (
    <ListItem
      id={`my-work-${item.id}`}
      itemLink={workItemLink}
      title={item.name}
      prependTitleElement={
        <div className="flex flex-shrink-0 items-center gap-1.5">
          <div className="grid size-4 flex-shrink-0 place-items-center">
            <WorkItemsOutline className="size-4 text-tertiary" />
          </div>
          <div className="text-caption-md-regular whitespace-nowrap text-tertiary">
            {item.project_identifier}-{item.sequence_id}
          </div>
        </div>
      }
      quickActionElement={
        <div className="flex items-center gap-2">
          {item.target_date && (
            <Tooltip label={t("due_date")}>
              <div
                className={cn(
                  "flex items-center gap-1 text-caption-md-regular whitespace-nowrap text-tertiary",
                  getIssueDueDateClassName(item.target_date, item.state_group)
                )}
              >
                <CalendarOutline className="size-3.5 flex-shrink-0" />
                {renderFormattedDate(item.target_date)}
              </div>
            </Tooltip>
          )}
          <Tooltip label={item.state_name}>
            <Icon size="md" icon={<StateGroupIcon stateGroup={item.state_group} color={item.state_color} />} />
          </Tooltip>
          <Tooltip label={item.priority}>
            <Icon size="md" icon={<PriorityIcon priority={item.priority} />} />
          </Tooltip>
        </div>
      }
      parentRef={parentRef}
      disableLink={false}
      className="!min-h-[38px] !flex-row !gap-0 rounded-md border-none !px-2 !py-2"
      itemClassName="!gap-2"
      linkClassName="!gap-2"
      titleClassName="text-body-sm-medium"
      leftElementClassName="!gap-2"
      onItemClick={handlePeekOverview}
      preventDefaultProgress
    />
  );
});

export const MyWorkWidget = observer(function MyWorkWidget(props: THomeWidgetProps) {
  const { workspaceSlug } = props;
  // refs
  const ref = useRef<HTMLDivElement>(null);
  // hooks
  const { data: currentUser } = useUser();
  const { t } = useTranslation();

  const { data, isLoading } = useSWR(
    workspaceSlug ? `WORKSPACE_MY_WORK_${workspaceSlug}` : null,
    workspaceSlug ? () => workspaceService.fetchMyWork(workspaceSlug) : null,
    { revalidateOnFocus: false }
  );

  const items = data?.results ?? [];
  const totalCount = data?.total_count ?? 0;

  return (
    <div ref={ref} className="-mx-2">
      <div className="mb-3 flex items-center justify-between px-2">
        <div className="flex items-center gap-2">
          <div className="text-body-sm-semibold text-tertiary">{t("home.my_work.title")}</div>
          {totalCount > 0 && <CountChip count={totalCount} />}
        </div>
        {currentUser?.id && (
          <Link
            href={`/${workspaceSlug}/profile/${currentUser.id}/assigned`}
            className="text-body-xs-medium text-accent-primary hover:underline"
          >
            {t("home.my_work.view_all")}
          </Link>
        )}
      </div>
      <div className="vertical-scrollbar scrollbar-sm flex max-h-[304px] flex-col overflow-y-auto">
        {isLoading && <WidgetLoader widgetKey={EWidgetKeys.RECENT_ACTIVITY} />}
        {!isLoading && items.length === 0 && (
          <div className="px-2 py-6 text-center text-body-sm-regular text-tertiary">{t("home.my_work.empty")}</div>
        )}
        {!isLoading &&
          items.map((item) => (
            <MyWorkItemRow key={item.id} item={item} parentRef={ref} workspaceSlug={workspaceSlug} />
          ))}
      </div>
    </div>
  );
});
