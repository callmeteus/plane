/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { STATE_GROUPS } from "@plane/constants";
import type { IState, TIssueParams, TStateGroups } from "@plane/types";
import { EIssuesStoreType } from "@plane/types";

/**
 * The project backlog is the work items whose state is in the backlog group. With the project's
 * `backlog_view` on, they get their own page and the work items list leaves them out.
 * The scope says which side of that split a list shows.
 */
export type TBacklogScope = "backlog" | "work_items";

export const BACKLOG_STATE_GROUP: TStateGroups = "backlog";

const ALL_STATE_GROUPS = Object.keys(STATE_GROUPS) as TStateGroups[];

/** Whether the project lists its backlog on its own page. */
export const isProjectBacklogEnabled = (project: { backlog_view?: boolean } | null | undefined): boolean =>
  !!project?.backlog_view;

/**
 * The backlog scope of a work item list: the Backlog page always shows the backlog, the work items
 * list shows the rest only while the project has the backlog view on. Every other list is unscoped.
 */
export const getBacklogScopeForStoreType = (
  storeType: EIssuesStoreType | undefined,
  project: { backlog_view?: boolean } | null | undefined
): TBacklogScope | undefined => {
  if (storeType === EIssuesStoreType.BACKLOG) return "backlog";
  if (storeType === EIssuesStoreType.PROJECT && isProjectBacklogEnabled(project)) return "work_items";
  return undefined;
};

/** The state groups a list in the given scope shows. */
export const getBacklogScopeStateGroups = (scope: TBacklogScope): TStateGroups[] =>
  scope === "backlog" ? [BACKLOG_STATE_GROUP] : ALL_STATE_GROUPS.filter((group) => group !== BACKLOG_STATE_GROUP);

/** Whether a work item in the given state group belongs in the scope. Unscoped lists and unknown groups keep it. */
export const isStateGroupInBacklogScope = (
  group: TStateGroups | undefined,
  scope: TBacklogScope | undefined
): boolean => {
  if (!scope || !group) return true;
  return getBacklogScopeStateGroups(scope).includes(group);
};

/** The list endpoint params that restrict a list to the scope, applied server side so counts match. */
export const getBacklogScopeFilterParams = (
  scope: TBacklogScope | undefined
): Partial<Record<TIssueParams, string>> => {
  if (!scope) return {};
  const allowedGroups = getBacklogScopeStateGroups(scope);
  return { exclude_state_group: ALL_STATE_GROUPS.filter((group) => !allowedGroups.includes(group)).join(",") };
};

const compareStates = (stateA: IState, stateB: IState) => {
  if (stateA.group === stateB.group) return stateA.sequence - stateB.sequence;
  return ALL_STATE_GROUPS.indexOf(stateA.group) - ALL_STATE_GROUPS.indexOf(stateB.group);
};

/**
 * The state a work item added to a list in the given scope gets: the project's default state when it
 * belongs in the scope, else the first state of the scope (the first unstarted one for the work items list).
 */
export const getBacklogScopeDefaultStateId = (
  states: IState[] | undefined,
  scope: TBacklogScope
): string | undefined => {
  const allowedGroups = getBacklogScopeStateGroups(scope);
  const scopedStates = (states ?? []).filter((state) => allowedGroups.includes(state.group)).toSorted(compareStates);
  if (scopedStates.length === 0) return undefined;

  const defaultState = scopedStates.find((state) => state.default);
  if (defaultState) return defaultState.id;

  if (scope === "work_items") {
    const firstUnstartedState = scopedStates.find((state) => state.group === "unstarted");
    if (firstUnstartedState) return firstUnstartedState.id;
  }

  return scopedStates[0].id;
};

/**
 * The state to create a work item with from a scoped list: the given state when it belongs in the scope,
 * else the scope's default state. Unscoped lists, and projects whose states aren't loaded yet, keep the given state.
 */
export const getBacklogScopeStateId = (
  stateId: string | null | undefined,
  states: IState[] | undefined,
  scope: TBacklogScope | undefined
): string | null | undefined => {
  if (!scope) return stateId;
  const currentState = stateId ? states?.find((state) => state.id === stateId) : undefined;
  if (currentState && isStateGroupInBacklogScope(currentState.group, scope)) return stateId;
  return getBacklogScopeDefaultStateId(states, scope) ?? stateId;
};
