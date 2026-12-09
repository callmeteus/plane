/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TGitHubPendingInstallation,
  TGitHubPendingInstallationResult,
  TIssueDevelopment,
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

  /** Installation made straight from GitHub (signed token from the setup callback) and the workspaces to pick. */
  async fetchPendingInstallation(token: string): Promise<TGitHubPendingInstallation> {
    return this.get(`/api/github/installations/pending/`, { params: { token } })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async linkPendingInstallation(token: string, workspaceSlug: string): Promise<TGitHubPendingInstallationResult> {
    return this.post(`/api/github/installations/pending/`, { token, workspace_slug: workspaceSlug })
      .then((response) => response?.data)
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
}
