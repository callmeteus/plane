/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { set } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import type { TIssueDevelopment, TWorkspaceGitHubInstallationResponse } from "@plane/types";
import { WorkspaceGitHubService } from "@/services/workspace-github.service";
import type { CoreRootStore } from "../root.store";

export interface IWorkspaceGitHubStore {
  installations: Record<string, TWorkspaceGitHubInstallationResponse>; // workspaceSlug -> installation
  development: Record<string, TIssueDevelopment>; // issueId -> development links
  // computed
  getInstallation: (workspaceSlug: string) => TWorkspaceGitHubInstallationResponse | undefined;
  getIssueDevelopment: (issueId: string) => TIssueDevelopment | undefined;
  // actions
  fetchInstallation: (workspaceSlug: string) => Promise<TWorkspaceGitHubInstallationResponse>;
  fetchConnectUrl: (workspaceSlug: string) => Promise<string>;
  syncInstallation: (workspaceSlug: string) => Promise<void>;
  disconnect: (workspaceSlug: string) => Promise<void>;
  fetchIssueDevelopment: (workspaceSlug: string, projectId: string, issueId: string) => Promise<TIssueDevelopment>;
}

export class WorkspaceGitHubStore implements IWorkspaceGitHubStore {
  installations: Record<string, TWorkspaceGitHubInstallationResponse> = {};
  development: Record<string, TIssueDevelopment> = {};
  // services
  service = new WorkspaceGitHubService();
  // root store
  rootStore;

  constructor(rootStore: CoreRootStore) {
    this.rootStore = rootStore;
    makeObservable(this, {
      installations: observable,
      development: observable,
      fetchInstallation: action,
      syncInstallation: action,
      disconnect: action,
      fetchIssueDevelopment: action,
    });
  }

  getInstallation = (workspaceSlug: string) => this.installations[workspaceSlug];

  getIssueDevelopment = (issueId: string) => this.development[issueId];

  fetchInstallation = async (workspaceSlug: string) => {
    const response = await this.service.fetchInstallation(workspaceSlug);
    runInAction(() => set(this.installations, [workspaceSlug], response));
    return response;
  };

  fetchConnectUrl = async (workspaceSlug: string) => {
    const { url } = await this.service.fetchConnectUrl(workspaceSlug);
    return url;
  };

  syncInstallation = async (workspaceSlug: string) => {
    const installation = await this.service.syncInstallation(workspaceSlug);
    runInAction(() =>
      set(this.installations, [workspaceSlug], {
        is_app_configured: this.installations[workspaceSlug]?.is_app_configured ?? true,
        installation,
      })
    );
  };

  disconnect = async (workspaceSlug: string) => {
    await this.service.disconnect(workspaceSlug);
    runInAction(() =>
      set(this.installations, [workspaceSlug], {
        is_app_configured: this.installations[workspaceSlug]?.is_app_configured ?? true,
        installation: null,
      })
    );
  };

  fetchIssueDevelopment = async (workspaceSlug: string, projectId: string, issueId: string) => {
    const development = await this.service.fetchIssueDevelopment(workspaceSlug, projectId, issueId);
    runInAction(() => set(this.development, [issueId], development));
    return development;
  };
}
