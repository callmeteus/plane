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
