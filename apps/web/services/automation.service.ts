/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { API_BASE_URL } from "@plane/constants";
import type {
  TAutomationCatalog,
  TAutomationManualRulesResponse,
  TAutomationManualRunResponse,
  TAutomationRule,
  TAutomationRulePayload,
  TAutomationRulesResponse,
  TAutomationRunsQuery,
  TAutomationRunsResponse,
} from "@plane/types";
// services
import { APIService } from "@/services/api.service";

/** A project's rules (`projectId` set) or the workspace's rules. */
export type TAutomationScopeRef = {
  workspaceSlug: string;
  projectId?: string;
};

const rulesBase = ({ workspaceSlug, projectId }: TAutomationScopeRef) =>
  projectId
    ? `/api/workspaces/${workspaceSlug}/projects/${projectId}/automations/`
    : `/api/workspaces/${workspaceSlug}/automations/`;

/** Automation rules (project and workspace scope), their run log, the editor catalog and manual runs. */
export class AutomationService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  async fetchRules(ref: TAutomationScopeRef): Promise<TAutomationRulesResponse> {
    return this.get(rulesBase(ref))
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async fetchRule(ref: TAutomationScopeRef, ruleId: string): Promise<TAutomationRule> {
    return this.get(`${rulesBase(ref)}${ruleId}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async createRule(ref: TAutomationScopeRef, data: TAutomationRulePayload): Promise<TAutomationRule> {
    return this.post(rulesBase(ref), data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async updateRule(
    ref: TAutomationScopeRef,
    ruleId: string,
    data: Partial<TAutomationRulePayload>
  ): Promise<TAutomationRule> {
    return this.patch(`${rulesBase(ref)}${ruleId}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async deleteRule(ref: TAutomationScopeRef, ruleId: string): Promise<void> {
    return this.delete(`${rulesBase(ref)}${ruleId}/`)
      .then(() => undefined)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Copy named "<name> (copy)", created disabled. */
  async duplicateRule(ref: TAutomationScopeRef, ruleId: string): Promise<TAutomationRule> {
    return this.post(`${rulesBase(ref)}${ruleId}/duplicate/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** `ids`: every rule of the scope, exactly once, in the new order. */
  async reorderRules(ref: TAutomationScopeRef, ids: string[]): Promise<TAutomationRulesResponse | undefined> {
    return this.post(`${rulesBase(ref)}reorder/`, { ids })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** The scope's run log, or one rule's (`query.ruleId`), newest first. */
  async fetchRuns(ref: TAutomationScopeRef, query: TAutomationRunsQuery = {}): Promise<TAutomationRunsResponse> {
    const { ruleId, status, cursor, perPage } = query;
    const url = ruleId ? `${rulesBase(ref)}${ruleId}/runs/` : `${rulesBase(ref)}runs/`;
    const params: Record<string, string | number> = {};
    if (status) params.status = status;
    if (cursor) params.cursor = cursor;
    if (perPage) params.per_page = perPage;
    return this.get(url, { params })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Everything the rule editor can build: triggers, conditions, actions and template smart values. */
  async fetchCatalog(workspaceSlug: string): Promise<TAutomationCatalog> {
    return this.get(`/api/workspaces/${workspaceSlug}/automations/catalog/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** Enabled manual rules that apply to the work item and that the user may run. */
  async fetchManualRules(
    workspaceSlug: string,
    projectId: string,
    issueId: string
  ): Promise<TAutomationManualRulesResponse> {
    return this.get(`/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/automations/manual/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  async runManualRule(
    workspaceSlug: string,
    projectId: string,
    issueId: string,
    ruleId: string
  ): Promise<TAutomationManualRunResponse> {
    return this.post(
      `/api/workspaces/${workspaceSlug}/projects/${projectId}/issues/${issueId}/automations/manual/${ruleId}/run/`
    )
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
