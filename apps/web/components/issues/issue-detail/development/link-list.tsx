/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { GitBranchOutline, GitCommitOutline, GitPullRequestOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type { TIssueDevelopmentLink } from "@plane/types";
import { calculateTimeAgo, renderFormattedDate } from "@plane/utils";
// local imports
import { DevelopmentStateBadge } from "./state-badge";

const KIND_ICONS = {
  branch: GitBranchOutline,
  commit: GitCommitOutline,
  pull_request: GitPullRequestOutline,
};

const reference = (link: TIssueDevelopmentLink) => {
  if (link.kind === "pull_request") return `#${link.external_id}`;
  if (link.kind === "commit") return link.external_id.slice(0, 7);
  return undefined;
};

type Props = {
  links: TIssueDevelopmentLink[];
};

/** Branches, commits or pull requests of a work item, each one a link to GitHub. */
export function IssueDevelopmentLinkList(props: Props) {
  const { links } = props;
  const { t } = useTranslation();

  return (
    <ul className="flex flex-col">
      {links.map((link) => {
        const Icon = KIND_ICONS[link.kind];
        const ref = reference(link);
        const details = [link.repository_full_name, ref, link.author_login].filter(Boolean).join(" · ");
        return (
          <li key={link.id}>
            <a
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`${t("issue.development.open_on_github")}: ${link.title || link.external_id}`}
              className="flex items-start gap-2 rounded-md px-2 py-1.5 hover:bg-layer-transparent-hover"
            >
              {link.author_avatar_url ? (
                <img
                  src={link.author_avatar_url}
                  alt=""
                  className="mt-0.5 size-4 shrink-0 rounded-full object-cover"
                  loading="lazy"
                />
              ) : (
                <Icon className="mt-0.5 size-4 shrink-0 text-tertiary" />
              )}
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-body-xs-medium text-primary">{link.title || link.external_id}</span>
                <span className="flex min-w-0 items-center gap-1 text-caption-sm-regular text-tertiary">
                  <span className="truncate">{details}</span>
                  {link.occurred_at && (
                    <Tooltip label={renderFormattedDate(new Date(link.occurred_at), "MMM d, yyyy h:mma")}>
                      <span className="shrink-0">· {calculateTimeAgo(link.occurred_at)}</span>
                    </Tooltip>
                  )}
                </span>
              </span>
              {link.kind !== "commit" && <DevelopmentStateBadge state={link.state} className="mt-0.5" />}
            </a>
          </li>
        );
      })}
    </ul>
  );
}
