/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { TWorkspaceIdentityGroup, TWorkspaceIdentityGroupFormData } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

/** Identity provider groups linked to a workspace (workspace admins only). */
export class WorkspaceIdentityGroupService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchGroups(workspaceSlug: string): Promise<TWorkspaceIdentityGroup[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/identity-groups/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createGroup(workspaceSlug: string, data: TWorkspaceIdentityGroupFormData): Promise<TWorkspaceIdentityGroup> {
    return this.post(`/api/workspaces/${workspaceSlug}/identity-groups/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateGroup(
    workspaceSlug: string,
    groupId: string,
    data: Partial<TWorkspaceIdentityGroupFormData>
  ): Promise<TWorkspaceIdentityGroup> {
    return this.patch(`/api/workspaces/${workspaceSlug}/identity-groups/${groupId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteGroup(workspaceSlug: string, groupId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/identity-groups/${groupId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
