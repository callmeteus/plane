/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import useSWR from "swr";
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TPluginSyncRun, TPluginSyncRunStatus } from "@plane/types";
import { renderFormattedDate, renderFormattedTime } from "@plane/utils";
// services
import { pluginService } from "@/services/plugin.service";

const PER_PAGE = 10;

export const RUN_STATUS_VARIANT: Record<TPluginSyncRunStatus, "success" | "warning" | "danger" | "neutral" | "info"> = {
  running: "info",
  success: "success",
  partial: "warning",
  error: "danger",
  skipped: "neutral",
};

export const runsKey = (workspaceSlug: string, projectId: string, pluginId: string, page: number) =>
  ["PLUGIN_SYNC_RUNS", workspaceSlug, projectId, pluginId, page] as const;

function RunRow(props: { run: TPluginSyncRun }) {
  const { run } = props;
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const notes = [
    ...new Set([
      ...run.errors.map((e) => (e.external_id ? `${e.external_id}: ${e.message}` : e.message)),
      ...run.warnings,
    ]),
  ];
  return (
    <div className="border-b border-subtle last:border-b-0">
      <button
        type="button"
        className="grid w-full grid-cols-[1.5fr_1fr_repeat(4,0.6fr)] items-center gap-2 px-3 py-2 text-left text-body-xs-regular text-primary hover:bg-layer-2"
        onClick={() => setOpen((value) => !value)}
        disabled={notes.length === 0}
        aria-expanded={open}
      >
        <span className="flex flex-col">
          <span>
            {renderFormattedDate(run.started_at)} {renderFormattedTime(run.started_at)}
          </span>
          <span className="text-caption-md-regular text-tertiary">{t(`plugins.runs.trigger.${run.trigger}`)}</span>
        </span>
        <span>
          <Badge size="sm" variant={RUN_STATUS_VARIANT[run.status]} label={t(`plugins.runs.status.${run.status}`)} />
        </span>
        <span>{run.created_count}</span>
        <span>{run.updated_count}</span>
        <span>{run.skipped_count}</span>
        <span className={run.failed_count ? "text-danger-primary" : undefined}>{run.failed_count}</span>
      </button>
      {open && notes.length > 0 && (
        <ul className="flex flex-col gap-1 bg-layer-2 px-3 py-2 text-caption-md-regular text-secondary">
          {run.has_more && <li>{t("plugins.runs.more")}</li>}
          {notes.map((note) => (
            <li key={note} className="break-words">
              {note}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** The link's sync history, newest first; a row expands to its errors and warnings. */
export function PluginSyncRuns(props: { workspaceSlug: string; projectId: string; pluginId: string }) {
  const { workspaceSlug, projectId, pluginId } = props;
  const { t } = useTranslation();
  const [page, setPage] = useState(1);
  const { data, isLoading } = useSWR(
    runsKey(workspaceSlug, projectId, pluginId, page),
    () => pluginService.listRuns(workspaceSlug, projectId, pluginId, page, PER_PAGE),
    { revalidateOnFocus: false, refreshInterval: 15000 }
  );
  const pages = data ? Math.max(Math.ceil(data.total / PER_PAGE), 1) : 1;

  return (
    <div className="flex flex-col gap-2">
      <h4 className="text-body-sm-medium text-primary">{t("plugins.runs.title")}</h4>
      {isLoading && !data ? (
        <Loader className="space-y-2">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : !data?.results.length ? (
        <p className="text-caption-md-regular text-tertiary">{t("plugins.runs.empty")}</p>
      ) : (
        <div className="overflow-x-auto rounded-md border border-subtle">
          <div className="min-w-[560px]">
            <div className="grid grid-cols-[1.5fr_1fr_repeat(4,0.6fr)] gap-2 border-b border-subtle bg-layer-2 px-3 py-2 text-caption-md-medium text-tertiary">
              <span>{t("plugins.runs.started")}</span>
              <span>{t("plugins.runs.status_label")}</span>
              <span>{t("plugins.runs.created")}</span>
              <span>{t("plugins.runs.updated")}</span>
              <span>{t("plugins.runs.skipped")}</span>
              <span>{t("plugins.runs.failed")}</span>
            </div>
            {data.results.map((run) => (
              <RunRow key={run.id} run={run} />
            ))}
          </div>
        </div>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label={t("plugins.runs.previous")}
            disabled={page <= 1}
            onClick={() => setPage((value) => Math.max(value - 1, 1))}
          />
          <span className="text-caption-md-regular text-tertiary">
            {page} / {pages}
          </span>
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label={t("plugins.runs.next")}
            disabled={page >= pages}
            onClick={() => setPage((value) => Math.min(value + 1, pages))}
          />
        </div>
      )}
    </div>
  );
}
