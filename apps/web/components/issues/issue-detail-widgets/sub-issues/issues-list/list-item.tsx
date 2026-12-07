/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef } from "react";
import { observer } from "mobx-react";
import { useTranslation } from "@plane/i18n";
import {
  ChevronRightOutline,
  CloseOutline,
  DeleteOutline,
  EditOutline,
  LinkOutline,
  MoreHorizontalOutline,
} from "@makeplane/propel/icons";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import type { TIssue, TIssueServiceType, TSubIssueOperations } from "@plane/types";
import { EIssueServiceType, EIssuesStoreType } from "@plane/types";
import { ControlLink } from "@plane/blocks/layout";
import { cn, generateWorkItemLink } from "@plane/utils";
// helpers
import { useSubIssueOperations } from "@/components/issues/issue-detail-widgets/sub-issues/helper";
import { WithDisplayPropertiesHOC } from "@/components/issues/issue-layouts/properties/with-display-properties-HOC";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useProject } from "@/hooks/store/use-project";
import { useProjectState } from "@/hooks/store/use-project-state";
import useIssuePeekOverviewRedirection from "@/hooks/use-issue-peek-overview-redirection";
import { usePlatformOS } from "@/hooks/use-platform-os";
// components
import { IssueIdentifier } from "@/components/issues/issue-detail/issue-identifier";
// local components
import { SubIssuesListItemProperties } from "./properties";
import { SubIssuesListRoot } from "./root";
import { useSubIssueTableColumns } from "./table";

type Props = {
  workspaceSlug: string;
  projectId: string;
  parentIssueId: string;
  rootIssueId: string;
  spacingLeft: number;
  canEdit: boolean;
  handleIssueCrudState: (
    key: "create" | "existing" | "update" | "delete",
    issueId: string,
    issue?: TIssue | null
  ) => void;
  subIssueOperations: TSubIssueOperations;
  issueId: string;
  issueServiceType?: TIssueServiceType;
  storeType?: EIssuesStoreType;
};

// stop expanding on its own past this depth (each level adds 22px of indentation)
const MAX_AUTO_EXPAND_SPACING = 10 + 22 * 8;

export const SubIssuesListItem = observer(function SubIssuesListItem(props: Props) {
  const {
    workspaceSlug,
    projectId,
    parentIssueId,
    rootIssueId,
    issueId,
    spacingLeft = 10,
    canEdit,
    handleIssueCrudState,
    subIssueOperations,
    issueServiceType = EIssueServiceType.ISSUES,
    storeType = EIssuesStoreType.PROJECT,
  } = props;
  const { t } = useTranslation();
  const {
    issue: { getIssueById },
  } = useIssueDetail(issueServiceType);
  const { getStateById } = useProjectState();
  const {
    subIssues: { subIssueHelpersByIssueId, setSubIssueHelpers },
  } = useIssueDetail();
  const { fetchSubIssues } = useSubIssueOperations(EIssueServiceType.ISSUES);
  const { toggleCreateIssueModal, toggleDeleteIssueModal } = useIssueDetail(issueServiceType);
  const project = useProject();
  const { handleRedirection } = useIssuePeekOverviewRedirection();
  const { isMobile } = usePlatformOS();
  const issue = getIssueById(issueId);

  // derived values
  const projectDetail = (issue && issue.project_id && project.getProjectById(issue.project_id)) || undefined;

  const subIssueHelpers = subIssueHelpersByIssueId(parentIssueId);
  const subIssueCount = issue?.sub_issues_count ?? 0;

  // every row follows the root work item's columns, so nested levels stay aligned
  const { columns, gridTemplateColumns, displayProperties } = useSubIssueTableColumns(
    rootIssueId,
    projectId,
    issueServiceType
  );
  const isDone = ["completed", "cancelled"].includes(getStateById(issue?.state_id)?.group ?? "");

  //
  const handleIssuePeekOverview = (workItem: TIssue) => handleRedirection(workspaceSlug, workItem, isMobile);

  // check if current issue is the root issue
  const isCurrentIssueRoot = issueId === rootIssueId;
  const isExpanded = subIssueHelpers.issue_visibility.includes(issueId);
  const canExpand = subIssueCount > 0 && !isCurrentIssueRoot && spacingLeft < MAX_AUTO_EXPAND_SPACING;

  // show the whole hierarchy: expand every item that has children once, when it first renders.
  // Collapsing it afterwards is respected (the ref keeps it from re-expanding).
  const hasAutoExpanded = useRef(false);
  useEffect(() => {
    if (!canExpand || isExpanded || hasAutoExpanded.current) return;
    hasAutoExpanded.current = true;
    const expand = async () => {
      setSubIssueHelpers(parentIssueId, "preview_loader", issueId);
      try {
        await fetchSubIssues(workspaceSlug, projectId, issueId);
      } catch (error) {
        // leave it collapsed; the chevron still lets the user retry
        console.error(error);
        return;
      } finally {
        setSubIssueHelpers(parentIssueId, "preview_loader", issueId);
      }
      // the helper toggles, so only flip it if the user didn't expand it in the meantime
      if (!subIssueHelpersByIssueId(parentIssueId).issue_visibility.includes(issueId))
        setSubIssueHelpers(parentIssueId, "issue_visibility", issueId);
    };
    void expand();
  }, [
    canExpand,
    isExpanded,
    fetchSubIssues,
    issueId,
    parentIssueId,
    projectId,
    setSubIssueHelpers,
    subIssueHelpersByIssueId,
    workspaceSlug,
  ]);

  const toggleExpanded = async () => {
    if (!isExpanded) {
      setSubIssueHelpers(parentIssueId, "preview_loader", issueId);
      await fetchSubIssues(workspaceSlug, projectId, issueId);
      setSubIssueHelpers(parentIssueId, "preview_loader", issueId);
    }
    setSubIssueHelpers(parentIssueId, "issue_visibility", issueId);
  };

  if (!issue) return <></>;

  const workItemLink = generateWorkItemLink({
    workspaceSlug,
    projectId: issue?.project_id,
    issueId: issue?.id,
    projectIdentifier: projectDetail?.identifier,
    sequenceId: issue?.sequence_id,
  });

  return (
    <div key={issueId}>
      <ControlLink
        id={`issue-${issue.id}`}
        href={workItemLink}
        onClick={() => handleIssuePeekOverview(issue)}
        className="w-full cursor-pointer"
      >
        {issue && (
          <div
            role="row"
            className="group relative grid min-h-10 w-full items-center border-b border-subtle transition-all hover:bg-layer-1-hover"
            style={{ gridTemplateColumns }}
          >
            <div className="flex min-w-0 items-center gap-2 py-1 pr-2" style={{ paddingLeft: `${spacingLeft}px` }}>
              <div className="flex size-5 flex-shrink-0 items-center justify-center">
                {/* disable the chevron when current issue is also the root issue*/}
                {subIssueCount > 0 && !isCurrentIssueRoot && (
                  <>
                    {subIssueHelpers.preview_loader.includes(issue.id) ? (
                      <div className="flex h-full w-full cursor-not-allowed items-center justify-center rounded-xs bg-layer-1 transition-all">
                        <LinkOutline width={14} height={14} className="animate-spin" />
                      </div>
                    ) : (
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-label={issue.name}
                        className="flex h-full w-full cursor-pointer items-center justify-center text-placeholder hover:text-tertiary"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          void toggleExpanded();
                        }}
                      >
                        <ChevronRightOutline
                          className={cn("size-3.5 transition-all", {
                            "rotate-90": subIssueHelpers.issue_visibility.includes(issue.id),
                          })}
                        />
                      </button>
                    )}
                  </>
                )}
              </div>
              <WithDisplayPropertiesHOC displayProperties={displayProperties || {}} displayPropertyKey="key">
                {/* done work items keep their key struck through, so the remaining ones stand out */}
                <div className={cn("flex-shrink-0", { "line-through": isDone })}>
                  {projectDetail && (
                    <IssueIdentifier
                      projectId={projectDetail.id}
                      issueTypeId={issue.type_id}
                      projectIdentifier={projectDetail.identifier}
                      issueSequenceId={issue.sequence_id}
                      size="xs"
                      variant="secondary"
                    />
                  )}
                </div>
              </WithDisplayPropertiesHOC>
              <Tooltip label={issue.name} layout="stacked" disabled={isMobile}>
                <span className="w-0 flex-1 truncate text-body-xs-regular text-primary">{issue.name}</span>
              </Tooltip>
            </div>

            <div
              role="presentation"
              className="contents text-body-xs-regular"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") e.stopPropagation();
              }}
            >
              <SubIssuesListItemProperties
                workspaceSlug={workspaceSlug}
                parentIssueId={parentIssueId}
                issueId={issueId}
                canEdit={canEdit}
                updateSubIssue={subIssueOperations.updateSubIssue}
                columns={columns}
                issue={issue}
              />
            </div>

            {/* The row's ControlLink activates on click and on Enter/Space, so the menu's own
                activation must not reach it. */}
            <div
              role="presentation"
              className="flex-shrink-0 text-body-xs-regular"
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") e.stopPropagation();
              }}
            >
              <Menu>
                <MenuTrigger
                  render={
                    <IconButton
                      variant="ghost"
                      size="sm"
                      aria-label={t("aria_labels.common.more_actions")}
                      icon={<Icon icon={MoreHorizontalOutline} />}
                    />
                  }
                />
                <MenuContent side="bottom" align="end">
                  {canEdit && (
                    <MenuItem
                      icon={<Icon icon={EditOutline} />}
                      label={t("issue.edit")}
                      onClick={() => {
                        handleIssueCrudState("update", parentIssueId, { ...issue });
                        toggleCreateIssueModal(true);
                      }}
                    />
                  )}
                  <MenuItem
                    icon={<Icon icon={LinkOutline} />}
                    label={t("issue.copy_link")}
                    onClick={() => {
                      subIssueOperations.copyLink(workItemLink);
                    }}
                  />
                  {canEdit && (
                    <MenuItem
                      icon={<Icon icon={CloseOutline} />}
                      label={
                        issueServiceType === EIssueServiceType.ISSUES
                          ? t("issue.remove.parent.label")
                          : t("issue.remove.label")
                      }
                      onClick={() => {
                        if (issue.project_id)
                          subIssueOperations.removeSubIssue(workspaceSlug, issue.project_id, parentIssueId, issue.id);
                      }}
                    />
                  )}
                  {canEdit && (
                    <MenuItem
                      icon={<Icon icon={DeleteOutline} />}
                      label={t("issue.delete.label")}
                      onClick={() => {
                        handleIssueCrudState("delete", parentIssueId, issue);
                        toggleDeleteIssueModal(issue.id);
                      }}
                    />
                  )}
                </MenuContent>
              </Menu>
            </div>
          </div>
        )}
      </ControlLink>

      {/* should not expand the current issue if it is also the root issue*/}
      {subIssueHelpers.issue_visibility.includes(issueId) &&
        issue.project_id &&
        subIssueCount > 0 &&
        !isCurrentIssueRoot && (
          <SubIssuesListRoot
            storeType={storeType}
            workspaceSlug={workspaceSlug}
            projectId={issue.project_id}
            parentIssueId={issue.id}
            rootIssueId={rootIssueId}
            spacingLeft={spacingLeft + 22}
            canEdit={canEdit}
            handleIssueCrudState={handleIssueCrudState}
            subIssueOperations={subIssueOperations}
          />
        )}
    </div>
  );
});
