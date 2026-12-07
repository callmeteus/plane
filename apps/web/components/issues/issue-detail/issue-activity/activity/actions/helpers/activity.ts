/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TIssueActivity } from "@plane/types";

export const getRelationActivityMessageKey = (activity: TIssueActivity | undefined): string | undefined => {
  if (!activity) return;

  switch (activity.field) {
    case "blocking":
      return activity.old_value === ""
        ? "issue.activity.relation.blocking_added"
        : "issue.activity.relation.blocking_removed";
    case "blocked_by":
      return activity.old_value === ""
        ? "issue.activity.relation.blocked_by_added"
        : "issue.activity.relation.blocked_by_removed";
    case "duplicate":
      return activity.old_value === ""
        ? "issue.activity.relation.duplicate_added"
        : "issue.activity.relation.duplicate_removed";
    case "relates_to":
      return activity.old_value === ""
        ? "issue.activity.relation.relates_to_added"
        : "issue.activity.relation.relates_to_removed";
  }

  return;
};
