/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/** A repository the workspace's GitHub App installation can access. */
export type TWorkspaceGitHubRepository = {
  id: string;
  repository_id: number;
  full_name: string;
  html_url: string;
  private: boolean;
};

/** The instance GitHub App installed on a GitHub account and linked to the workspace. */
export type TWorkspaceGitHubInstallation = {
  id: string;
  installation_id: number;
  account_login: string;
  account_type: "User" | "Organization";
  account_avatar_url: string;
  repository_selection: "all" | "selected";
  suspended_at: string | null;
  manage_url: string;
  created_at: string;
  repositories: TWorkspaceGitHubRepository[];
};

export type TWorkspaceGitHubInstallationResponse = {
  is_app_configured: boolean;
  installation: TWorkspaceGitHubInstallation | null;
};

/** A GitHub App installation made straight from GitHub, waiting for the user to pick its workspace. */
export type TGitHubPendingInstallation = {
  account_login: string;
  account_type: string;
  account_avatar_url: string;
  /** Workspaces the user admins */
  workspaces: { id: string; slug: string; name: string; logo_url: string | null }[];
};

export type TGitHubPendingInstallationResult = {
  workspace_slug: string;
  /** Linked, but the repositories couldn't be loaded */
  sync_failed: boolean;
};

export type TIssueDevelopmentLinkKind = "branch" | "commit" | "pull_request";

/** Pull requests: open | draft | merged | closed. Branches: active | deleted. Commits: empty. */
export type TIssueDevelopmentLinkState = "open" | "draft" | "merged" | "closed" | "active" | "deleted" | "";

/** A branch, commit or pull request that mentions the work item's key. */
export type TIssueDevelopmentLink = {
  id: string;
  kind: TIssueDevelopmentLinkKind;
  repository_full_name: string;
  /** branch name, commit sha or pull request number */
  external_id: string;
  url: string;
  /** branch name, first line of the commit message or pull request title */
  title: string;
  state: TIssueDevelopmentLinkState;
  author_login: string;
  author_avatar_url: string;
  occurred_at: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

/** The "Development" panel of a work item. */
export type TIssueDevelopment = {
  /** whether the workspace has a GitHub installation */
  is_connected: boolean;
  suggested_branch_name: string;
  branches: TIssueDevelopmentLink[];
  /** newest commits only; see commits_count */
  commits: TIssueDevelopmentLink[];
  commits_count: number;
  pull_requests: TIssueDevelopmentLink[];
};
