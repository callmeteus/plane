/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { ChevronDownOutline, ChevronRightOutline, RefreshOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import type { TAutomationRun, TAutomationRunStatus } from "@plane/types";
import { calculateTimeAgo, renderFormattedDate, renderFormattedTime } from "@plane/utils";
// hooks
import { useAutomation } from "@/hooks/store/use-automation";
import type { TAutomationScopeRef } from "@/store/automation.store";
// local imports
import { triggerLabel } from "./helpers";
import { AutomationOptionSelect } from "./option-select";
import { AUTOMATION_RUN_STATUSES, AutomationRunStatusBadge } from "./run-status-badge";

type Props = {
  scopeRef: TAutomationScopeRef;
  /** Only this rule's runs (the editor of an existing rule). */
  ruleId?: string;
  /** Link of a rule's editor, for the rule column. */
  getRuleHref?: (ruleId: string) => string;
};

const ALL_STATUSES = "all";

const RunRow = observer(function RunRow(props: {
  run: TAutomationRun;
  workspaceSlug: string;
  showRule: boolean;
  getRuleHref?: (ruleId: string) => string;
}) {
  const { run, workspaceSlug, showRule, getRuleHref } = props;
  const { t } = useTranslation();
  const [isExpanded, setIsExpanded] = useState(false);
  const hasDetails = run.actions.length > 0 || !!run.error || !!run.event?.summary;

  return (
    <li className="border-b border-subtle last:border-b-0">
      <div className="flex flex-col gap-1.5 px-3 py-2 md:grid md:grid-cols-[1.5rem_8rem_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_6rem] md:items-center md:gap-3">
        <div className="hidden md:block">
          {hasDetails && (
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={isExpanded}
              aria-label={t("automation_rules.run_log.toggle_details")}
              onClick={() => setIsExpanded((value) => !value)}
              icon={<Icon icon={isExpanded ? ChevronDownOutline : ChevronRightOutline} />}
            />
          )}
        </div>
        <Tooltip label={`${renderFormattedDate(run.created_at)}, ${renderFormattedTime(run.created_at)}`}>
          <span className="text-caption-md-regular text-secondary">{calculateTimeAgo(run.created_at)}</span>
        </Tooltip>
        <div className="min-w-0 truncate text-body-xs-medium text-primary">
          {showRule && getRuleHref ? (
            <Link href={getRuleHref(run.rule)} className="hover:underline">
              {run.rule_name}
            </Link>
          ) : (
            run.rule_name
          )}
        </div>
        <div className="min-w-0 truncate text-body-xs-regular text-secondary">
          {run.issue ? (
            <Link
              href={`/${workspaceSlug}/browse/${run.issue.key}/`}
              className="hover:underline"
              title={run.issue.name}
            >
              <span className="font-medium text-primary">{run.issue.key}</span> {run.issue.name}
            </Link>
          ) : (
            <span className="text-tertiary">{t("automation_rules.run_log.no_work_item")}</span>
          )}
        </div>
        <div className="min-w-0 truncate text-body-xs-regular text-secondary">{triggerLabel(t, run.trigger_type)}</div>
        <div className="flex items-center gap-2">
          <AutomationRunStatusBadge status={run.status} />
          {hasDetails && (
            <button
              type="button"
              className="text-caption-md-medium text-accent-primary hover:underline md:hidden"
              onClick={() => setIsExpanded((value) => !value)}
            >
              {t("automation_rules.run_log.toggle_details")}
            </button>
          )}
        </div>
      </div>
      {isExpanded && (
        <div className="flex flex-col gap-2 bg-layer-1 px-3 py-2 md:pl-12">
          {run.event?.summary && (
            <p className="text-caption-md-regular text-secondary">
              {run.event.url ? (
                <a href={run.event.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                  {run.event.summary}
                </a>
              ) : (
                run.event.summary
              )}
            </p>
          )}
          {run.actions.length > 0 && (
            <ol className="flex flex-col gap-1">
              {run.actions
                .map((action, position) => ({ action, step: position + 1 }))
                .map(({ action, step }) => (
                  <li key={`${step}-${action.type}`} className="flex flex-wrap items-center gap-2">
                    <span className="text-caption-md-medium text-primary">
                      {step}. {t(`automation_rules.actions.${action.type}`)}
                    </span>
                    <AutomationRunStatusBadge status={action.status} />
                    {action.message && <span className="text-caption-md-regular text-tertiary">{action.message}</span>}
                  </li>
                ))}
            </ol>
          )}
          {run.error && <p className="text-caption-md-regular text-danger-primary">{run.error}</p>}
          <p className="text-caption-md-regular text-tertiary">
            {t("automation_rules.run_log.duration", { ms: run.duration_ms })}
            {run.depth > 0 && ` · ${t("automation_rules.run_log.depth", { depth: run.depth })}`}
          </p>
        </div>
      )}
    </li>
  );
});

/** The run log of a scope or of one rule: newest first, filterable by status, paginated. */
export const AutomationRunLog = observer(function AutomationRunLog(props: Props) {
  const { scopeRef, ruleId, getRuleHref } = props;
  const { t } = useTranslation();
  const [status, setStatus] = useState<TAutomationRunStatus | undefined>(undefined);
  const { fetchRuns, getRunLog } = useAutomation();
  const query = { ruleId, status };
  const log = getRunLog(scopeRef, query);
  const swrKey = `AUTOMATION_RUNS_${scopeRef.projectId ?? scopeRef.workspaceSlug}_${ruleId ?? "all"}_${status ?? "all"}`;

  const { isLoading, mutate } = useSWR(swrKey, () => fetchRuns(scopeRef, query), { revalidateOnFocus: false });

  const showError = () =>
    setToast({ type: "error", title: t("toast.error"), message: t("automation_rules.run_log.load_error") });

  const statusOptions = [
    { id: ALL_STATUSES, label: t("automation_rules.run_log.all_statuses") },
    ...AUTOMATION_RUN_STATUSES.map((item) => ({ id: item, label: t(`automation_rules.run_status.${item}`) })),
  ];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <AutomationOptionSelect
          className="w-48"
          options={statusOptions}
          value={status ?? ALL_STATUSES}
          onChange={(value) => setStatus(value === ALL_STATUSES ? undefined : (value as TAutomationRunStatus))}
          placeholder={t("automation_rules.run_log.status")}
        />
        <IconButton
          type="button"
          variant="ghost"
          size="md"
          aria-label={t("automation_rules.run_log.refresh")}
          onClick={() => void mutate().catch(showError)}
          icon={<Icon icon={RefreshOutline} />}
        />
      </div>
      {isLoading && !log?.runs.length ? (
        <Loader className="flex flex-col gap-2">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : !log?.runs.length ? (
        <p className="rounded-lg border border-dashed border-subtle px-4 py-6 text-center text-body-xs-regular text-tertiary">
          {t("automation_rules.run_log.empty")}
        </p>
      ) : (
        <div className="overflow-hidden rounded-lg border border-subtle">
          <div className="hidden border-b border-subtle bg-layer-1 px-3 py-2 text-caption-md-medium text-tertiary md:grid md:grid-cols-[1.5rem_8rem_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_6rem] md:gap-3">
            <span />
            <span>{t("automation_rules.run_log.time")}</span>
            <span>{t("automation_rules.run_log.rule")}</span>
            <span>{t("automation_rules.run_log.work_item")}</span>
            <span>{t("automation_rules.run_log.trigger")}</span>
            <span>{t("automation_rules.run_log.status")}</span>
          </div>
          <ul>
            {log.runs.map((run) => (
              <RunRow
                key={run.id}
                run={run}
                workspaceSlug={scopeRef.workspaceSlug}
                showRule={!ruleId}
                getRuleHref={getRuleHref}
              />
            ))}
          </ul>
        </div>
      )}
      {log?.hasMore && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            loading={log.isLoading}
            label={t("automation_rules.run_log.load_more")}
            onClick={() => void fetchRuns(scopeRef, query, true).catch(showError)}
          />
        </div>
      )}
    </div>
  );
});
