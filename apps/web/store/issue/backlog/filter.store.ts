/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import type { EIssueFilterType } from "@plane/constants";
import type { IIssueFiltersResponse } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";
// local imports
import type { IProjectIssues, IProjectIssuesFilter } from "../project";
import { ProjectIssuesFilter } from "../project";
import type { IIssueRootStore } from "../root.store";

export type IBacklogIssuesFilter = IProjectIssuesFilter;

/**
 * Filters of the project Backlog page: the project's work items in backlog-group states.
 * The scope is applied server side on every fetch, so the user's filters can't widen it,
 * and the user's filters and display options are their own, kept apart from the work items list's.
 */
export class BacklogIssuesFilter extends ProjectIssuesFilter implements IBacklogIssuesFilter {
  constructor(_rootStore: IIssueRootStore) {
    super(_rootStore, "backlog");
  }

  protected override getIssuesStore(): IProjectIssues {
    return this.rootIssueStore.backlogIssues;
  }

  protected override getLocalFiltersKey(): EIssuesStoreType {
    return EIssuesStoreType.BACKLOG;
  }

  protected override async fetchUserFilters(workspaceSlug: string, projectId: string): Promise<IIssueFiltersResponse> {
    return this.handleIssuesLocalFilters.get(
      EIssuesStoreType.BACKLOG,
      workspaceSlug,
      projectId,
      this.rootIssueStore.currentUserId
    );
  }

  protected override async saveUserFilters(
    workspaceSlug: string,
    projectId: string,
    filterType: EIssueFilterType,
    filters: Partial<IIssueFiltersResponse>
  ): Promise<void> {
    this.handleIssuesLocalFilters.set(
      EIssuesStoreType.BACKLOG,
      filterType,
      workspaceSlug,
      projectId,
      this.rootIssueStore.currentUserId,
      filters
    );
  }
}
