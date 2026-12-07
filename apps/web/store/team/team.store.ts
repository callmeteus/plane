/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { difference, intersection, orderBy, set, unset } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import type { EUserProjectRoles, TLoader, TTeam, TTeamFormData, TTeamProjectAccess } from "@plane/types";
import { TeamService } from "@/services/team.service";
import type { CoreRootStore } from "../root.store";

export interface ITeamStore {
  loader: Record<string, TLoader>; // workspaceSlug -> loader
  teamMap: Record<string, TTeam>; // teamId -> team
  workspaceTeamIds: Record<string, string[]>; // workspaceSlug -> teamIds
  projectTeamAccesses: Record<string, TTeamProjectAccess[]>; // projectId -> team accesses
  // computed
  getWorkspaceTeams: (workspaceSlug: string) => TTeam[] | undefined;
  getTeamById: (teamId: string) => TTeam | undefined;
  // actions
  fetchTeams: (workspaceSlug: string) => Promise<TTeam[]>;
  createTeam: (workspaceSlug: string, data: TTeamFormData) => Promise<TTeam>;
  saveTeam: (workspaceSlug: string, teamId: string, data: TTeamFormData) => Promise<TTeam>;
  deleteTeam: (workspaceSlug: string, teamId: string) => Promise<void>;
  fetchProjectTeamAccesses: (workspaceSlug: string, projectId: string) => Promise<TTeamProjectAccess[]>;
  grantProjectTeamAccess: (
    workspaceSlug: string,
    projectId: string,
    teamId: string,
    role: EUserProjectRoles
  ) => Promise<void>;
  updateProjectTeamAccess: (
    workspaceSlug: string,
    projectId: string,
    accessId: string,
    role: EUserProjectRoles
  ) => Promise<void>;
  revokeProjectTeamAccess: (workspaceSlug: string, projectId: string, accessId: string) => Promise<void>;
}

export class TeamStore implements ITeamStore {
  loader: Record<string, TLoader> = {};
  teamMap: Record<string, TTeam> = {};
  workspaceTeamIds: Record<string, string[]> = {};
  projectTeamAccesses: Record<string, TTeamProjectAccess[]> = {};
  // services
  teamService = new TeamService();
  // root store
  rootStore;

  constructor(rootStore: CoreRootStore) {
    this.rootStore = rootStore;
    makeObservable(this, {
      loader: observable,
      teamMap: observable,
      workspaceTeamIds: observable,
      projectTeamAccesses: observable,
      fetchProjectTeamAccesses: action,
      grantProjectTeamAccess: action,
      updateProjectTeamAccess: action,
      revokeProjectTeamAccess: action,
      fetchTeams: action,
      createTeam: action,
      saveTeam: action,
      deleteTeam: action,
    });
  }

  getWorkspaceTeams = computedFn((workspaceSlug: string) => {
    const teamIds = this.workspaceTeamIds[workspaceSlug];
    if (!teamIds) return undefined;
    const teams = teamIds.map((teamId) => this.teamMap[teamId]).filter((team): team is TTeam => !!team);
    return orderBy(teams, (team) => team.name.toLowerCase());
  });

  getTeamById = computedFn((teamId: string) => this.teamMap[teamId]);

  private upsertTeam = (workspaceSlug: string, team: TTeam) => {
    runInAction(() => {
      set(this.teamMap, [team.id], team);
      const teamIds = this.workspaceTeamIds[workspaceSlug] ?? [];
      if (!teamIds.includes(team.id)) set(this.workspaceTeamIds, [workspaceSlug], [...teamIds, team.id]);
    });
    return team;
  };

  fetchTeams = async (workspaceSlug: string) => {
    if (!this.workspaceTeamIds[workspaceSlug]) set(this.loader, [workspaceSlug], "init-loader");
    try {
      const teams = await this.teamService.fetchTeams(workspaceSlug);
      runInAction(() => {
        teams.forEach((team) => set(this.teamMap, [team.id], team));
        set(
          this.workspaceTeamIds,
          [workspaceSlug],
          teams.map((team) => team.id)
        );
        set(this.loader, [workspaceSlug], "loaded");
      });
      return teams;
    } catch (error) {
      runInAction(() => set(this.loader, [workspaceSlug], "loaded"));
      throw error;
    }
  };

  createTeam = async (workspaceSlug: string, data: TTeamFormData) => {
    const team = await this.teamService.createTeam(workspaceSlug, data);
    return this.upsertTeam(workspaceSlug, team);
  };

  /** Apply a form's changes: details, then added/removed members and lead changes. */
  saveTeam = async (workspaceSlug: string, teamId: string, data: TTeamFormData) => {
    const current = this.teamMap[teamId];
    if (!current || current.name !== data.name || current.description !== data.description)
      await this.teamService.updateTeam(workspaceSlug, teamId, { name: data.name, description: data.description });

    const currentMemberIds = current?.member_ids ?? [];
    const currentLeadIds = current?.lead_ids ?? [];
    const addedMemberIds = difference(data.member_ids, currentMemberIds);
    const addedLeads = addedMemberIds.filter((memberId) => data.lead_ids.includes(memberId));
    const addedNonLeads = difference(addedMemberIds, addedLeads);
    const leadChanges = intersection(currentMemberIds, data.member_ids).filter(
      (memberId) => data.lead_ids.includes(memberId) !== currentLeadIds.includes(memberId)
    );

    try {
      await Promise.all([
        ...(addedLeads.length ? [this.teamService.addTeamMembers(workspaceSlug, teamId, addedLeads, true)] : []),
        ...(addedNonLeads.length ? [this.teamService.addTeamMembers(workspaceSlug, teamId, addedNonLeads)] : []),
        ...leadChanges.map((memberId) =>
          this.teamService.updateTeamMember(workspaceSlug, teamId, memberId, data.lead_ids.includes(memberId))
        ),
        ...difference(currentMemberIds, data.member_ids).map((memberId) =>
          this.teamService.removeTeamMember(workspaceSlug, teamId, memberId)
        ),
      ]);
    } finally {
      // refresh even after a partial failure so the list shows what was actually saved
      const team = await this.teamService.fetchTeam(workspaceSlug, teamId);
      this.upsertTeam(workspaceSlug, team);
    }
    return this.teamMap[teamId];
  };

  deleteTeam = async (workspaceSlug: string, teamId: string) => {
    await this.teamService.deleteTeam(workspaceSlug, teamId);
    runInAction(() => {
      unset(this.teamMap, [teamId]);
      set(
        this.workspaceTeamIds,
        [workspaceSlug],
        (this.workspaceTeamIds[workspaceSlug] ?? []).filter((id) => id !== teamId)
      );
    });
  };

  fetchProjectTeamAccesses = async (workspaceSlug: string, projectId: string) => {
    const accesses = await this.teamService.fetchProjectTeamAccesses(workspaceSlug, projectId);
    runInAction(() => set(this.projectTeamAccesses, [projectId], accesses));
    return accesses;
  };

  /** Team access changes who is in the project: reload the accesses, the members and the current user's roles. */
  private refreshProjectAccess = async (workspaceSlug: string, projectId: string) => {
    await Promise.all([
      this.fetchProjectTeamAccesses(workspaceSlug, projectId),
      this.rootStore.memberRoot.project.fetchProjectMembers(workspaceSlug, projectId, true),
      this.rootStore.user.permission.fetchUserProjectPermissions(workspaceSlug),
      ...(this.workspaceTeamIds[workspaceSlug] ? [this.fetchTeams(workspaceSlug)] : []),
    ]);
  };

  grantProjectTeamAccess = async (
    workspaceSlug: string,
    projectId: string,
    teamId: string,
    role: EUserProjectRoles
  ) => {
    await this.teamService.grantProjectTeamAccess(workspaceSlug, projectId, teamId, role);
    await this.refreshProjectAccess(workspaceSlug, projectId);
  };

  updateProjectTeamAccess = async (
    workspaceSlug: string,
    projectId: string,
    accessId: string,
    role: EUserProjectRoles
  ) => {
    await this.teamService.updateProjectTeamAccess(workspaceSlug, projectId, accessId, role);
    await this.refreshProjectAccess(workspaceSlug, projectId);
  };

  revokeProjectTeamAccess = async (workspaceSlug: string, projectId: string, accessId: string) => {
    await this.teamService.revokeProjectTeamAccess(workspaceSlug, projectId, accessId);
    await this.refreshProjectAccess(workspaceSlug, projectId);
  };
}
