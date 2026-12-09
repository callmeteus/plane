/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TIssueDevelopmentLink, TIssueDevelopmentLinkState } from "@plane/types";
import { cn } from "@plane/utils";

// GitHub's colors: open green, draft grey, merged purple, closed red
const STATE_CLASSNAMES: Record<Exclude<TIssueDevelopmentLinkState, "">, string> = {
  open: "bg-label-emerald-bg text-label-emerald-text",
  draft: "bg-label-grey-bg text-label-grey-text",
  merged: "bg-label-purple-bg text-label-purple-text",
  closed: "bg-label-crimson-bg text-label-crimson-text",
  active: "bg-label-emerald-bg text-label-emerald-text",
  deleted: "bg-label-grey-bg text-label-grey-text",
};

// The pull request state that says the most about the work: anything still open wins over finished ones
const PULL_REQUEST_STATE_PRIORITY: TIssueDevelopmentLinkState[] = ["open", "draft", "merged", "closed"];

export const getMostRelevantPullRequestState = (
  pullRequests: TIssueDevelopmentLink[]
): TIssueDevelopmentLinkState | undefined =>
  PULL_REQUEST_STATE_PRIORITY.find((state) => pullRequests.some((pullRequest) => pullRequest.state === state));

type Props = {
  state: TIssueDevelopmentLinkState | undefined;
  className?: string;
};

export function DevelopmentStateBadge(props: Props) {
  const { state, className } = props;
  const { t } = useTranslation();
  if (!state) return null;

  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center rounded-sm px-1.5 text-caption-sm-medium uppercase",
        STATE_CLASSNAMES[state],
        className
      )}
    >
      {t(`issue.development.state.${state}`)}
    </span>
  );
}
