/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type { EUserProjectRoles, TTeam, TTeamFormData, TTeamProjectAccess } from "@plane/types";
// services
import { APIService } from "@/services/api.service";

export class TeamService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchTeams(workspaceSlug: string): Promise<TTeam[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/teams/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fetchTeam(workspaceSlug: string, teamId: string): Promise<TTeam> {
    return this.get(`/api/workspaces/${workspaceSlug}/teams/${teamId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createTeam(workspaceSlug: string, data: Partial<TTeamFormData>): Promise<TTeam> {
    return this.post(`/api/workspaces/${workspaceSlug}/teams/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateTeam(
    workspaceSlug: string,
    teamId: string,
    data: Partial<Pick<TTeamFormData, "name" | "description">>
  ): Promise<TTeam> {
    return this.patch(`/api/workspaces/${workspaceSlug}/teams/${teamId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteTeam(workspaceSlug: string, teamId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/teams/${teamId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async addTeamMembers(workspaceSlug: string, teamId: string, memberIds: string[], isLead = false): Promise<TTeam> {
    return this.post(`/api/workspaces/${workspaceSlug}/teams/${teamId}/members/`, {
      member_ids: memberIds,
      is_lead: isLead,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateTeamMember(workspaceSlug: string, teamId: string, memberId: string, isLead: boolean): Promise<TTeam> {
    return this.patch(`/api/workspaces/${workspaceSlug}/teams/${teamId}/members/${memberId}/`, { is_lead: isLead })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async removeTeamMember(workspaceSlug: string, teamId: string, memberId: string): Promise<TTeam> {
    return this.delete(`/api/workspaces/${workspaceSlug}/teams/${teamId}/members/${memberId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fetchProjectTeamAccesses(workspaceSlug: string, projectId: string): Promise<TTeamProjectAccess[]> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async grantProjectTeamAccess(
    workspaceSlug: string,
    projectId: string,
    teamId: string,
    role: EUserProjectRoles
  ): Promise<TTeamProjectAccess> {
    return this.post(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/`, { team_id: teamId, role })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateProjectTeamAccess(
    workspaceSlug: string,
    projectId: string,
    accessId: string,
    role: EUserProjectRoles
  ): Promise<TTeamProjectAccess> {
    return this.patch(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/${accessId}/`, { role })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async revokeProjectTeamAccess(workspaceSlug: string, projectId: string, accessId: string): Promise<void> {
    return this.delete(`/api/workspaces/${workspaceSlug}/projects/${projectId}/teams/${accessId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
