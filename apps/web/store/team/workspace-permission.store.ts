/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { set } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import { EUserPermissions } from "@plane/constants";
import type { TWorkspacePermissionKey, TWorkspacePermissionSetting, TWorkspacePermissions } from "@plane/types";
import { WorkspacePermissionService } from "@/services/workspace-permission.service";
import type { CoreRootStore } from "../root.store";

export interface IWorkspacePermissionStore {
  myPermissions: Record<string, TWorkspacePermissions>; // workspaceSlug -> what the current user may do
  settings: Record<string, TWorkspacePermissionSetting[]>; // workspaceSlug -> admin settings
  // computed
  canPerform: (workspaceSlug: string, key: TWorkspacePermissionKey) => boolean;
  // actions
  fetchMyPermissions: (workspaceSlug: string) => Promise<TWorkspacePermissions>;
  fetchSettings: (workspaceSlug: string) => Promise<TWorkspacePermissionSetting[]>;
  updateSetting: (
    workspaceSlug: string,
    key: TWorkspacePermissionKey,
    data: Partial<Omit<TWorkspacePermissionSetting, "key">>
  ) => Promise<void>;
}

export class WorkspacePermissionStore implements IWorkspacePermissionStore {
  myPermissions: Record<string, TWorkspacePermissions> = {};
  settings: Record<string, TWorkspacePermissionSetting[]> = {};
  // services
  service = new WorkspacePermissionService();
  // root store
  rootStore;

  constructor(rootStore: CoreRootStore) {
    this.rootStore = rootStore;
    makeObservable(this, {
      myPermissions: observable,
      settings: observable,
      fetchMyPermissions: action,
      fetchSettings: action,
      updateSetting: action,
    });
  }

  /**
   * Whether the current user may perform a workspace action. Until the server answers, fall back to the
   * default (admins and members may), so actions don't flicker for the common case.
   */
  canPerform = computedFn((workspaceSlug: string, key: TWorkspacePermissionKey) => {
    const permissions = this.myPermissions[workspaceSlug];
    if (permissions) return permissions[key];
    const role = this.rootStore.user.permission.getWorkspaceRoleByWorkspaceSlug(workspaceSlug);
    return role === EUserPermissions.ADMIN || role === EUserPermissions.MEMBER;
  });

  fetchMyPermissions = async (workspaceSlug: string) => {
    const permissions = await this.service.fetchMyPermissions(workspaceSlug);
    runInAction(() => set(this.myPermissions, [workspaceSlug], permissions));
    return permissions;
  };

  fetchSettings = async (workspaceSlug: string) => {
    const settings = await this.service.fetchSettings(workspaceSlug);
    runInAction(() => set(this.settings, [workspaceSlug], settings));
    return settings;
  };

  updateSetting = async (
    workspaceSlug: string,
    key: TWorkspacePermissionKey,
    data: Partial<Omit<TWorkspacePermissionSetting, "key">>
  ) => {
    const settings = await this.service.updateSetting(workspaceSlug, key, data);
    runInAction(() => set(this.settings, [workspaceSlug], settings));
    // the admin editing this is always allowed, but keep the cached answer in line with the new settings
    await this.fetchMyPermissions(workspaceSlug);
  };
}
