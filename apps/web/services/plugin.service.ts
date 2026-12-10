/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TPluginExternalStatus,
  TPluginOption,
  TPluginSettingsValues,
  TPluginSyncRunPage,
  TPluginTestResult,
  TProjectPlugin,
  TProjectPluginDetail,
  TWorkspacePlugin,
} from "@plane/types";
// services
import { APIService } from "@/services/api.service";

const workspaceBase = (workspaceSlug: string) => `/api/workspaces/${workspaceSlug}/plugins/`;
const projectBase = (workspaceSlug: string, projectId: string) =>
  `/api/workspaces/${workspaceSlug}/projects/${projectId}/plugins/`;

/** Plugins of a workspace (settings, connection test, dynamic options) and project links (see plane/plugins/views.py). */
export class PluginService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private async unwrap<T>(promise: Promise<{ data: T } | undefined>): Promise<T> {
    return promise
      .then((response) => response?.data as T)
      .catch((error: { response?: { data?: unknown } }) => {
        throw error?.response?.data;
      });
  }

  // workspace
  async listWorkspacePlugins(workspaceSlug: string): Promise<TWorkspacePlugin[]> {
    return this.unwrap(this.get(workspaceBase(workspaceSlug)));
  }

  async getWorkspacePlugin(workspaceSlug: string, pluginId: string): Promise<TWorkspacePlugin> {
    return this.unwrap(this.get(`${workspaceBase(workspaceSlug)}${pluginId}/`));
  }

  async updateWorkspacePlugin(
    workspaceSlug: string,
    pluginId: string,
    data: { is_enabled?: boolean; settings?: TPluginSettingsValues }
  ): Promise<TWorkspacePlugin> {
    return this.unwrap(this.patch(`${workspaceBase(workspaceSlug)}${pluginId}/`, data));
  }

  async testWorkspacePlugin(
    workspaceSlug: string,
    pluginId: string,
    settings: TPluginSettingsValues
  ): Promise<TPluginTestResult> {
    return this.unwrap(this.post(`${workspaceBase(workspaceSlug)}${pluginId}/test/`, { settings }));
  }

  async listOptions(
    workspaceSlug: string,
    pluginId: string,
    source: string,
    params: Record<string, string>
  ): Promise<TPluginOption[]> {
    return this.unwrap(this.get(`${workspaceBase(workspaceSlug)}${pluginId}/options/${source}/`, { params }));
  }

  // project
  async listProjectPlugins(workspaceSlug: string, projectId: string): Promise<TProjectPlugin[]> {
    return this.unwrap(this.get(projectBase(workspaceSlug, projectId)));
  }

  async getProjectPlugin(workspaceSlug: string, projectId: string, pluginId: string): Promise<TProjectPluginDetail> {
    return this.unwrap(this.get(`${projectBase(workspaceSlug, projectId)}${pluginId}/`));
  }

  async saveProjectPlugin(
    workspaceSlug: string,
    projectId: string,
    pluginId: string,
    data: { is_enabled?: boolean; settings: TPluginSettingsValues }
  ): Promise<TProjectPluginDetail> {
    return this.unwrap(this.put(`${projectBase(workspaceSlug, projectId)}${pluginId}/`, data));
  }

  async unlinkProjectPlugin(workspaceSlug: string, projectId: string, pluginId: string): Promise<void> {
    return this.unwrap(this.delete(`${projectBase(workspaceSlug, projectId)}${pluginId}/`));
  }

  async listExternalStatuses(
    workspaceSlug: string,
    projectId: string,
    pluginId: string,
    params: Record<string, string>
  ): Promise<TPluginExternalStatus[]> {
    return this.unwrap(this.get(`${projectBase(workspaceSlug, projectId)}${pluginId}/statuses/`, { params }));
  }

  async syncNow(workspaceSlug: string, projectId: string, pluginId: string): Promise<{ queued: boolean }> {
    return this.unwrap(this.post(`${projectBase(workspaceSlug, projectId)}${pluginId}/sync/`, {}));
  }

  async listRuns(
    workspaceSlug: string,
    projectId: string,
    pluginId: string,
    page: number,
    perPage = 20
  ): Promise<TPluginSyncRunPage> {
    return this.unwrap(
      this.get(`${projectBase(workspaceSlug, projectId)}${pluginId}/runs/`, { params: { page, per_page: perPage } })
    );
  }
}

export const pluginService = new PluginService();
