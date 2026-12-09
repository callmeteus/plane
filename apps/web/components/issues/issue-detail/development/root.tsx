/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { IconButton } from "@makeplane/propel/components/icon-button";
import {
  ChevronRightOutline,
  CopyOutline,
  GitBranchOutline,
  GitCommitOutline,
  GitPullRequestOutline,
} from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TIssueDevelopmentLink, TIssueDevelopmentLinkKind } from "@plane/types";
import { cn, copyTextToClipboard } from "@plane/utils";
// hooks
import { useWorkspaceGitHub } from "@/hooks/store/use-workspace-github";
// local imports
import { IssueDetailSidebarGroup } from "../sidebar-group";
import { IssueDevelopmentLinkList } from "./link-list";
import { DevelopmentStateBadge, getMostRelevantPullRequestState } from "./state-badge";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

type TSummaryRow = {
  kind: TIssueDevelopmentLinkKind;
  icon: typeof GitBranchOutline;
  label: string;
  links: TIssueDevelopmentLink[];
  badge?: React.ReactNode;
  footnote?: string;
};

function CopyValue(props: { value: string; label: string }) {
  const { value, label } = props;
  const { t } = useTranslation();

  const handleCopy = () => {
    void copyTextToClipboard(value).then(() =>
      setToast({ type: "success", title: t("issue.development.copied"), message: value })
    );
  };

  return (
    <div className="flex min-w-0 items-center gap-1 rounded-md border border-subtle bg-layer-1 py-0.5 pr-0.5 pl-2">
      <code className="min-w-0 flex-1 truncate font-code text-caption-md-regular text-secondary" title={value}>
        {value}
      </code>
      <IconButton
        type="button"
        variant="ghost"
        size="sm"
        aria-label={label}
        onClick={handleCopy}
        icon={<CopyOutline />}
      />
    </div>
  );
}

/**
 * Jira-like "Development" panel: GitHub branches, commits and pull requests that mention the work item's ID,
 * plus a suggested branch name. Hidden when the workspace has no GitHub installation and nothing is linked.
 */
export const IssueDevelopmentSection = observer(function IssueDevelopmentSection(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  // states
  const [openKind, setOpenKind] = useState<TIssueDevelopmentLinkKind | null>(null);
  // hooks
  const { t } = useTranslation();
  const { getIssueDevelopment, fetchIssueDevelopment } = useWorkspaceGitHub();
  // fetched again whenever the detail page or the peek overview mounts
  useSWR(
    workspaceSlug && projectId && issueId ? `ISSUE_DEVELOPMENT_${workspaceSlug}_${projectId}_${issueId}` : null,
    () => fetchIssueDevelopment(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: false, revalidateOnMount: true, dedupingInterval: 2000 }
  );
  // derived values
  const development = getIssueDevelopment(issueId);
  if (!development) return null;

  const { branches, commits, commits_count, pull_requests, suggested_branch_name, is_connected } = development;
  const hasLinks = branches.length + commits_count + pull_requests.length > 0;
  if (!is_connected && !hasLinks) return null;

  const rows: TSummaryRow[] = [
    {
      kind: "branch",
      icon: GitBranchOutline,
      label: t("issue.development.branches", { count: branches.length }),
      links: branches,
    },
    {
      kind: "commit",
      icon: GitCommitOutline,
      label: t("issue.development.commits", { count: commits_count }),
      links: commits,
      footnote:
        commits_count > commits.length
          ? t("issue.development.latest_commits", { shown: commits.length, total: commits_count })
          : undefined,
    },
    {
      kind: "pull_request",
      icon: GitPullRequestOutline,
      label: t("issue.development.pull_requests", { count: pull_requests.length }),
      links: pull_requests,
      badge: <DevelopmentStateBadge state={getMostRelevantPullRequestState(pull_requests)} />,
    },
  ];
  const visibleRows = rows.filter((row) => row.links.length > 0);
  const issueKey = suggested_branch_name.split("-").slice(0, 2).join("-");

  return (
    <IssueDetailSidebarGroup label={t("issue.development.title")}>
      {visibleRows.length > 0 ? (
        <div className="flex flex-col">
          {visibleRows.map((row) => {
            const isOpen = openKind === row.kind;
            const Icon = row.icon;
            return (
              <div key={row.kind} className="flex flex-col">
                <button
                  type="button"
                  className="flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-body-xs-medium text-primary hover:bg-layer-transparent-hover"
                  onClick={() => setOpenKind(isOpen ? null : row.kind)}
                  aria-expanded={isOpen}
                >
                  <Icon className="size-4 shrink-0 text-tertiary" />
                  <span className="flex-1 truncate">{row.label}</span>
                  {row.badge}
                  <ChevronRightOutline
                    className={cn("size-3.5 shrink-0 text-tertiary transition-transform duration-200", {
                      "rotate-90": isOpen,
                    })}
                  />
                </button>
                {isOpen && (
                  <div className="flex flex-col pb-1 pl-4">
                    <IssueDevelopmentLinkList links={row.links} />
                    {row.footnote && (
                      <span className="px-2 pt-1 text-caption-sm-regular text-tertiary">{row.footnote}</span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <p className="px-2 text-caption-md-regular text-tertiary">{t("issue.development.empty", { key: issueKey })}</p>
      )}

      <div className="flex flex-col gap-1.5 border-t border-subtle pt-2">
        <span className="px-0.5 text-caption-md-medium text-tertiary">{t("issue.development.create_branch")}</span>
        <CopyValue value={suggested_branch_name} label={t("issue.development.copy_branch_name")} />
        <CopyValue value={`git checkout -b ${suggested_branch_name}`} label={t("issue.development.copy_command")} />
      </div>
    </IssueDetailSidebarGroup>
  );
});
