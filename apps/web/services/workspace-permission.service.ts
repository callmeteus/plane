/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TWorkspacePermissionKey, TWorkspacePermissionSetting, TWorkspacePermissions } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

export class WorkspacePermissionService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchMyPermissions(workspaceSlug: string): Promise<TWorkspacePermissions> {
    return this.get(`/api/workspaces/${workspaceSlug}/permissions/me/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fetchSettings(workspaceSlug: string): Promise<TWorkspacePermissionSetting[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/permissions/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateSetting(
    workspaceSlug: string,
    key: TWorkspacePermissionKey,
    data: Partial<Omit<TWorkspacePermissionSetting, "key">>
  ): Promise<TWorkspacePermissionSetting[]> {
    return this.patch(`/api/workspaces/${workspaceSlug}/permissions/${key}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
