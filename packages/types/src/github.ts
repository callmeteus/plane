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

/** What happens on GitHub that a project GitHub automation reacts to. */
export type TProjectGitHubAutomationTrigger =
  | "branch_created"
  | "commit_pushed"
  | "pull_request_opened"
  | "pull_request_draft"
  | "pull_request_ready_for_review"
  | "pull_request_merged"
  | "pull_request_closed"
  | "pull_request_reopened";

/** State groups a rule can be limited to (empty = any). */
export type TProjectGitHubAutomationStateGroup = "backlog" | "unstarted" | "started" | "completed" | "cancelled";

/**
 * A project rule: when `trigger` happens on a branch / commit / pull request linked to a work item that is in
 * one of `from_state_ids` and in one of `from_state_groups` (each ignored when empty), move it to `to_state_id`.
 * Rules are evaluated in `sort_order`; only the first matching rule of a trigger is applied.
 */
export type TProjectGitHubAutomation = {
  id: string;
  name: string;
  is_enabled: boolean;
  trigger: TProjectGitHubAutomationTrigger;
  from_state_ids: string[];
  from_state_groups: TProjectGitHubAutomationStateGroup[];
  to_state_id: string;
  sort_order: number;
  project_id: string;
  created_at: string;
  updated_at: string;
};

/** Writable fields of a rule. */
export type TProjectGitHubAutomationPayload = Pick<
  TProjectGitHubAutomation,
  "name" | "is_enabled" | "trigger" | "from_state_ids" | "from_state_groups" | "to_state_id"
>;

export type TProjectGitHubAutomationsResponse = {
  /** whether the workspace has a GitHub installation */
  is_connected: boolean;
  automations: TProjectGitHubAutomation[];
};
