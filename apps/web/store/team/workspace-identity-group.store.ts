/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { orderBy, set } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import type { TWorkspaceIdentityGroup, TWorkspaceIdentityGroupFormData } from "@plane/types";
import { WorkspaceIdentityGroupService } from "@/services/workspace-identity-group.service";
import type { CoreRootStore } from "../root.store";

export interface IWorkspaceIdentityGroupStore {
  groups: Record<string, TWorkspaceIdentityGroup[]>; // workspaceSlug -> linked groups
  // computed
  getWorkspaceGroups: (workspaceSlug: string) => TWorkspaceIdentityGroup[] | undefined;
  // actions
  fetchGroups: (workspaceSlug: string) => Promise<TWorkspaceIdentityGroup[]>;
  createGroup: (workspaceSlug: string, data: TWorkspaceIdentityGroupFormData) => Promise<TWorkspaceIdentityGroup>;
  updateGroup: (
    workspaceSlug: string,
    groupId: string,
    data: Partial<TWorkspaceIdentityGroupFormData>
  ) => Promise<TWorkspaceIdentityGroup>;
  deleteGroup: (workspaceSlug: string, groupId: string) => Promise<void>;
}

export class WorkspaceIdentityGroupStore implements IWorkspaceIdentityGroupStore {
  groups: Record<string, TWorkspaceIdentityGroup[]> = {};
  // services
  service = new WorkspaceIdentityGroupService();
  // root store
  rootStore;

  constructor(rootStore: CoreRootStore) {
    this.rootStore = rootStore;
    makeObservable(this, {
      groups: observable,
      fetchGroups: action,
      createGroup: action,
      updateGroup: action,
      deleteGroup: action,
    });
  }

  getWorkspaceGroups = computedFn((workspaceSlug: string) => {
    const groups = this.groups[workspaceSlug];
    if (!groups) return undefined;
    return orderBy(groups, (group) => group.group_name.toLowerCase());
  });

  fetchGroups = async (workspaceSlug: string) => {
    const groups = await this.service.fetchGroups(workspaceSlug);
    runInAction(() => set(this.groups, [workspaceSlug], groups));
    return groups;
  };

  createGroup = async (workspaceSlug: string, data: TWorkspaceIdentityGroupFormData) => {
    const group = await this.service.createGroup(workspaceSlug, data);
    runInAction(() => set(this.groups, [workspaceSlug], [...(this.groups[workspaceSlug] ?? []), group]));
    return group;
  };

  updateGroup = async (workspaceSlug: string, groupId: string, data: Partial<TWorkspaceIdentityGroupFormData>) => {
    const group = await this.service.updateGroup(workspaceSlug, groupId, data);
    runInAction(() =>
      set(
        this.groups,
        [workspaceSlug],
        (this.groups[workspaceSlug] ?? []).map((item) => (item.id === groupId ? group : item))
      )
    );
    return group;
  };

  deleteGroup = async (workspaceSlug: string, groupId: string) => {
    await this.service.deleteGroup(workspaceSlug, groupId);
    runInAction(() =>
      set(
        this.groups,
        [workspaceSlug],
        (this.groups[workspaceSlug] ?? []).filter((item) => item.id !== groupId)
      )
    );
  };
}
