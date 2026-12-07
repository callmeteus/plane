/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { TLogoProps } from "./common";
import type { EUserProjectRoles } from "./project";

export type TTeam = {
  id: string;
  name: string;
  description: string;
  logo_props: TLogoProps;
  workspace: string;
  member_ids: string[];
  lead_ids: string[];
  project_ids: string[];
  created_at: string;
  updated_at: string;
};

export type TTeamFormData = {
  name: string;
  description: string;
  member_ids: string[];
  lead_ids: string[];
};

export type TTeamProjectAccess = {
  id: string;
  team: string;
  team_name: string;
  project: string;
  role: EUserProjectRoles;
  created_at: string;
};

export type TWorkspacePermissionKey = "create_projects" | "view_analytics" | "export_data" | "invite_members";

export type TWorkspacePermissionSetting = {
  key: TWorkspacePermissionKey;
  /** Every workspace member holds the permission (admins always do, guests never do). */
  members_allowed: boolean;
  /** Teams whose members hold it when `members_allowed` is off. */
  team_ids: string[];
};

export type TWorkspacePermissions = Record<TWorkspacePermissionKey, boolean>;
