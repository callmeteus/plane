/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TIssueDevelopment,
  TProjectGitHubAutomation,
  TProjectGitHubAutomationPayload,
  TProjectGitHubAutomationsResponse,
  TWorkspaceGitHubInstallation,
  TWorkspaceGitHubInstallationResponse,
} from "@plane/types";
// services
import { APIService } from "@/services/api.service";

/** The workspace's GitHub App installation and the GitHub development links of work items. */
export class WorkspaceGitHubService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchInstallation(workspaceSlug: string): Promise<TWorkspaceGitHubInstallationResponse> {
    return this.get(`/api/workspaces/${workspaceSlug}/github/installation/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** GitHub URL where a workspace admin installs the app (carries a signed, short-lived state). */
  async fetchConnectUrl(workspaceSlug: string): Promise<{ url: string }> {
    return this.get(`/api/workspaces/${workspaceSlug}/github/installation/connect/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async syncInstallation(workspaceSlug: string): Promise<TWorkspaceGitHubInstallation> {
    return this.post(`/api/workspaces/${workspaceSlug}/github/installation/sync/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async disconnect(workspaceSlug: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/github/installation/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fetchIssueDevelopment(workspaceSlug: string, projectId: string, issueId: string): Promise<TIssueDevelopment> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/development/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The project's GitHub automation rules, in evaluation order. */
  async fetchProjectAutomations(workspaceSlug: string, projectId: string): Promise<TProjectGitHubAutomationsResponse> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/github-automations/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createProjectAutomation(
    workspaceSlug: string,
    projectId: string,
    data: TProjectGitHubAutomationPayload
  ): Promise<TProjectGitHubAutomation> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/github-automations/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateProjectAutomation(
    workspaceSlug: string,
    projectId: string,
    automationId: string,
    data: Partial<TProjectGitHubAutomationPayload>
  ): Promise<TProjectGitHubAutomation> {
    return this.patch(
      `/api/workspaces/${workspaceSlug}/projects/${projectId}/github-automations/${automationId}/`,
      data
    )
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteProjectAutomation(workspaceSlug: string, projectId: string, automationId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/projects/${projectId}/github-automations/${automationId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** `ids`: every rule of the project, in the new order. */
  async reorderProjectAutomations(
    workspaceSlug: string,
    projectId: string,
    ids: string[]
  ): Promise<TProjectGitHubAutomation[]> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/github-automations/reorder/`, { ids })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
