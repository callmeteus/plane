/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef } from "react";
import { useParams } from "next/navigation";
import type { TIssueGroupByOptions } from "@plane/types";
// services
import { IssueService } from "@/services/issue";
// store
import { store } from "@/lib/store-context";

const issueService = new IssueService();

/**
 * When grouping by parent, the group headers show each parent's identifier and title. A parent the list didn't
 * load (filtered out, or on another page) is fetched once so its header can show it.
 */
export const useGroupByParentDetails = (groupBy: TIssueGroupByOptions | undefined, groupIds: string[]) => {
  const { workspaceSlug, projectId } = useParams();
  const requestedIds = useRef(new Set<string>());
  const groupIdsKey = groupIds.join(",");

  useEffect(() => {
    if (groupBy !== "parent" || !workspaceSlug || !projectId) return;
    const { getIssueById, addIssue } = store.issue.issues;
    const missingIds = groupIdsKey
      .split(",")
      .filter(
        (groupId) => groupId && groupId !== "None" && !getIssueById(groupId) && !requestedIds.current.has(groupId)
      );
    missingIds.forEach((parentId) => {
      requestedIds.current.add(parentId);
      issueService
        .retrieve(workspaceSlug.toString(), projectId.toString(), parentId)
        .then((parent) => addIssue([parent]))
        .catch((error: unknown) => console.error(error));
    });
  }, [groupBy, groupIdsKey, workspaceSlug, projectId]);
};
