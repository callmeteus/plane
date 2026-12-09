/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { set } from "lodash-es";
import { action, makeObservable, observable, runInAction } from "mobx";
import { computedFn } from "mobx-utils";
import type {
  TAutomationCatalog,
  TAutomationManualRule,
  TAutomationRule,
  TAutomationRulePayload,
  TAutomationRun,
  TAutomationRunStatus,
} from "@plane/types";
// services
import { AutomationService } from "@/services/automation.service";
import type { TAutomationScopeRef } from "@/services/automation.service";
import type { CoreRootStore } from "./root.store";

export type { TAutomationScopeRef };

/** One page-able run log: the scope's, or one rule's, optionally filtered by status. */
export type TAutomationRunLog = {
  runs: TAutomationRun[];
  nextCursor: string | undefined;
  hasMore: boolean;
  isLoading: boolean;
};

export type TAutomationRunLogQuery = {
  ruleId?: string;
  status?: TAutomationRunStatus;
};

const RUNS_PER_PAGE = 25;

/** "project:<id>" or "workspace:<slug>" */
export const getAutomationScopeKey = ({ workspaceSlug, projectId }: TAutomationScopeRef) =>
  projectId ? `project:${projectId}` : `workspace:${workspaceSlug}`;

const getRunLogKey = (ref: TAutomationScopeRef, query: TAutomationRunLogQuery) =>
  `${getAutomationScopeKey(ref)}|${query.ruleId ?? "*"}|${query.status ?? "*"}`;

export interface IAutomationStore {
  rulesMap: Record<string, TAutomationRule>; // ruleId -> rule
  ruleIdsByScope: Record<string, string[]>; // scope key -> rule ids in sort order
  catalogs: Record<string, TAutomationCatalog>; // workspaceSlug -> catalog
  runLogs: Record<string, TAutomationRunLog>; // run log key -> runs
  // computed
  getRules: (ref: TAutomationScopeRef) => TAutomationRule[] | undefined;
  getRuleById: (ruleId: string) => TAutomationRule | undefined;
  getCatalog: (workspaceSlug: string) => TAutomationCatalog | undefined;
  getRunLog: (ref: TAutomationScopeRef, query: TAutomationRunLogQuery) => TAutomationRunLog | undefined;
  // actions
  fetchRules: (ref: TAutomationScopeRef) => Promise<TAutomationRule[]>;
  fetchRule: (ref: TAutomationScopeRef, ruleId: string) => Promise<TAutomationRule>;
  createRule: (ref: TAutomationScopeRef, data: TAutomationRulePayload) => Promise<TAutomationRule>;
  updateRule: (
    ref: TAutomationScopeRef,
    ruleId: string,
    data: Partial<TAutomationRulePayload>
  ) => Promise<TAutomationRule>;
  deleteRule: (ref: TAutomationScopeRef, ruleId: string) => Promise<void>;
  duplicateRule: (ref: TAutomationScopeRef, ruleId: string) => Promise<TAutomationRule>;
  reorderRules: (ref: TAutomationScopeRef, ids: string[]) => Promise<void>;
  fetchCatalog: (workspaceSlug: string) => Promise<TAutomationCatalog>;
  fetchRuns: (ref: TAutomationScopeRef, query: TAutomationRunLogQuery, loadMore?: boolean) => Promise<void>;
  fetchManualRules: (workspaceSlug: string, projectId: string, issueId: string) => Promise<TAutomationManualRule[]>;
  runManualRule: (workspaceSlug: string, projectId: string, issueId: string, ruleId: string) => Promise<string>;
}

export class AutomationStore implements IAutomationStore {
  rulesMap: Record<string, TAutomationRule> = {};
  ruleIdsByScope: Record<string, string[]> = {};
  catalogs: Record<string, TAutomationCatalog> = {};
  runLogs: Record<string, TAutomationRunLog> = {};
  // services
  service = new AutomationService();
  // root store
  rootStore;

  constructor(rootStore: CoreRootStore) {
    this.rootStore = rootStore;
    makeObservable(this, {
      rulesMap: observable,
      ruleIdsByScope: observable,
      catalogs: observable,
      runLogs: observable,
      fetchRules: action,
      fetchRule: action,
      createRule: action,
      updateRule: action,
      deleteRule: action,
      duplicateRule: action,
      reorderRules: action,
      fetchCatalog: action,
      fetchRuns: action,
    });
  }

  getRules = computedFn((ref: TAutomationScopeRef) => {
    const ids = this.ruleIdsByScope[getAutomationScopeKey(ref)];
    if (!ids) return undefined;
    return ids.map((id) => this.rulesMap[id]).filter((rule): rule is TAutomationRule => !!rule);
  });

  getRuleById = (ruleId: string) => this.rulesMap[ruleId];

  getCatalog = (workspaceSlug: string) => this.catalogs[workspaceSlug];

  getRunLog = (ref: TAutomationScopeRef, query: TAutomationRunLogQuery) => this.runLogs[getRunLogKey(ref, query)];

  /** Stores the rules of a scope in the given order (rules missing from `rules` drop out of the scope). */
  private setScopeRules = (ref: TAutomationScopeRef, rules: TAutomationRule[]) => {
    rules.forEach((rule) => set(this.rulesMap, [rule.id], rule));
    set(
      this.ruleIdsByScope,
      [getAutomationScopeKey(ref)],
      rules.map((rule) => rule.id)
    );
  };

  fetchRules = async (ref: TAutomationScopeRef) => {
    const response = await this.service.fetchRules(ref);
    const rules = response?.results ?? [];
    runInAction(() => this.setScopeRules(ref, rules));
    return rules;
  };

  fetchRule = async (ref: TAutomationScopeRef, ruleId: string) => {
    const rule = await this.service.fetchRule(ref, ruleId);
    runInAction(() => set(this.rulesMap, [rule.id], rule));
    return rule;
  };

  createRule = async (ref: TAutomationScopeRef, data: TAutomationRulePayload) => {
    const rule = await this.service.createRule(ref, data);
    runInAction(() => {
      set(this.rulesMap, [rule.id], rule);
      const key = getAutomationScopeKey(ref);
      const ids = this.ruleIdsByScope[key];
      if (ids) set(this.ruleIdsByScope, [key], [...ids, rule.id]);
    });
    return rule;
  };

  updateRule = async (ref: TAutomationScopeRef, ruleId: string, data: Partial<TAutomationRulePayload>) => {
    const previous = this.rulesMap[ruleId];
    // optimistic, so switches flip right away
    if (previous) runInAction(() => set(this.rulesMap, [ruleId], { ...previous, ...data }));
    try {
      const rule = await this.service.updateRule(ref, ruleId, data);
      runInAction(() => set(this.rulesMap, [rule.id], rule));
      return rule;
    } catch (error) {
      if (previous) runInAction(() => set(this.rulesMap, [ruleId], previous));
      throw error;
    }
  };

  deleteRule = async (ref: TAutomationScopeRef, ruleId: string) => {
    await this.service.deleteRule(ref, ruleId);
    runInAction(() => {
      const key = getAutomationScopeKey(ref);
      const ids = this.ruleIdsByScope[key];
      if (ids)
        set(
          this.ruleIdsByScope,
          [key],
          ids.filter((id) => id !== ruleId)
        );
      delete this.rulesMap[ruleId];
    });
  };

  duplicateRule = async (ref: TAutomationScopeRef, ruleId: string) => {
    const rule = await this.service.duplicateRule(ref, ruleId);
    // the copy's place in the order is the server's call
    await this.fetchRules(ref).catch(() =>
      runInAction(() => {
        set(this.rulesMap, [rule.id], rule);
        const key = getAutomationScopeKey(ref);
        set(this.ruleIdsByScope, [key], [...(this.ruleIdsByScope[key] ?? []), rule.id]);
      })
    );
    return rule;
  };

  reorderRules = async (ref: TAutomationScopeRef, ids: string[]) => {
    const key = getAutomationScopeKey(ref);
    const previous = this.ruleIdsByScope[key];
    runInAction(() => set(this.ruleIdsByScope, [key], ids));
    try {
      const response = await this.service.reorderRules(ref, ids);
      if (response?.results) {
        const rules = response.results;
        runInAction(() => this.setScopeRules(ref, rules));
      }
    } catch (error) {
      if (previous) runInAction(() => set(this.ruleIdsByScope, [key], previous));
      throw error;
    }
  };

  fetchCatalog = async (workspaceSlug: string) => {
    const catalog = await this.service.fetchCatalog(workspaceSlug);
    runInAction(() => set(this.catalogs, [workspaceSlug], catalog));
    return catalog;
  };

  fetchRuns = async (ref: TAutomationScopeRef, query: TAutomationRunLogQuery, loadMore = false) => {
    const key = getRunLogKey(ref, query);
    const current = this.runLogs[key];
    if (loadMore && (!current?.hasMore || current.isLoading)) return;
    runInAction(() =>
      set(this.runLogs, [key], {
        runs: current?.runs ?? [],
        nextCursor: current?.nextCursor,
        hasMore: current?.hasMore ?? false,
        isLoading: true,
      })
    );
    try {
      const response = await this.service.fetchRuns(ref, {
        ruleId: query.ruleId,
        status: query.status,
        cursor: loadMore ? current?.nextCursor : undefined,
        perPage: RUNS_PER_PAGE,
      });
      runInAction(() =>
        set(this.runLogs, [key], {
          runs: loadMore ? [...(current?.runs ?? []), ...(response?.results ?? [])] : (response?.results ?? []),
          nextCursor: response?.next_cursor,
          hasMore: !!response?.next_page_results,
          isLoading: false,
        })
      );
    } catch (error) {
      runInAction(() => set(this.runLogs, [key, "isLoading"], false));
      throw error;
    }
  };

  fetchManualRules = async (workspaceSlug: string, projectId: string, issueId: string) => {
    const response = await this.service.fetchManualRules(workspaceSlug, projectId, issueId);
    return response?.results ?? [];
  };

  runManualRule = async (workspaceSlug: string, projectId: string, issueId: string, ruleId: string) => {
    const response = await this.service.runManualRule(workspaceSlug, projectId, issueId, ruleId);
    return response?.run_id;
  };
}
