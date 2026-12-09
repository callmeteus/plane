/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { Switch } from "@makeplane/propel/components/switch";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { ArrowLeftOutline } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import type { TAutomationRunAs, TAutomationScope } from "@plane/types";
// components
import { ProjectSelect } from "@/components/dropdowns/project/project-select";
// hooks
import { useAutomation } from "@/hooks/store/use-automation";
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
import { useWorkspaceGitHub } from "@/hooks/store/use-workspace-github";
import { useAppRouter } from "@/hooks/use-app-router";
import type { TAutomationScopeRef } from "@/store/automation.store";
// local imports
import type { TAutomationEditorContext } from "./editor-context";
import { AutomationEditorContext } from "./editor-context";
import {
  AutomationActionsSection,
  AutomationConditionsSection,
  AutomationFlowConnector,
  AutomationTriggerSection,
} from "./editor-sections";
import type { TRuleDraft } from "./helpers";
import {
  DEFAULT_SMART_VALUES,
  buildTemplateDraft,
  draftToPayload,
  emptyDraft,
  groupServerErrors,
  isTemplateKey,
  ruleToDraft,
  validateDraft,
} from "./helpers";
import { AutomationOptionSelect } from "./option-select";
import { AutomationRunLog } from "./run-log";

type Props = {
  workspaceSlug: string;
  /** Set for project rules; unset for workspace rules. */
  projectId?: string;
  /** Unset for a new rule. */
  ruleId?: string;
  /** List route, where Save and Cancel go back to. */
  basePath: string;
};

function SettingRow(props: { title: string; description?: string; control: ReactNode }) {
  const { title, description, control } = props;
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-body-xs-medium text-primary">{title}</span>
        {description && <span className="text-caption-md-regular text-tertiary">{description}</span>}
      </div>
      <div className="shrink-0 pt-0.5">{control}</div>
    </div>
  );
}

/** Full-page rule editor: When → If → Then on the left, name and run settings on the right. */
export const AutomationRuleEditor = observer(function AutomationRuleEditor(props: Props) {
  const { workspaceSlug, projectId, ruleId, basePath } = props;
  const scope: TAutomationScope = projectId ? "project" : "workspace";
  const scopeRef: TAutomationScopeRef = useMemo(() => ({ workspaceSlug, projectId }), [workspaceSlug, projectId]);
  // states
  const [draft, setDraft] = useState<TRuleDraft | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isSaving, setIsSaving] = useState(false);
  const [projectMode, setProjectMode] = useState<"all" | "selected">("all");
  // hooks
  const { t } = useTranslation();
  const router = useAppRouter();
  const searchParams = useSearchParams();
  const { fetchCatalog, getCatalog, fetchRule, getRuleById, createRule, updateRule } = useAutomation();
  const { getProjectStates, fetchProjectStates } = useProjectState();
  const { fetchInstallation, getInstallation } = useWorkspaceGitHub();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const canEdit =
    scope === "project"
      ? allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId)
      : allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const catalog = getCatalog(workspaceSlug);
  const rule = ruleId ? getRuleById(ruleId) : undefined;
  const states = getProjectStates(projectId);
  const templateKey = searchParams.get("template");

  const { error: catalogError } = useSWR(`AUTOMATION_CATALOG_${workspaceSlug}`, () => fetchCatalog(workspaceSlug), {
    revalidateOnFocus: false,
  });
  const { error: ruleError } = useSWR(
    ruleId ? `AUTOMATION_RULE_${ruleId}` : null,
    () => (ruleId ? fetchRule(scopeRef, ruleId) : undefined),
    { revalidateOnFocus: false }
  );
  const hasGitHubTriggers = !!catalog?.triggers.some((trigger) => trigger.group === "github");
  useSWR(
    hasGitHubTriggers ? `WORKSPACE_GITHUB_INSTALLATION_${workspaceSlug}` : null,
    // the repository list is a convenience: without access to it repositories are typed by hand
    () => fetchInstallation(workspaceSlug).catch(() => undefined),
    { revalidateOnFocus: false }
  );
  useEffect(() => {
    if (projectId && !states) void fetchProjectStates(workspaceSlug, projectId).catch(() => undefined);
  }, [projectId, states, workspaceSlug, fetchProjectStates]);

  // the working copy starts from the rule, a template or blank, once
  useEffect(() => {
    if (draft) return;
    if (ruleId) {
      if (!rule) return;
      const initial = ruleToDraft(rule);
      setProjectMode(initial.project_ids.length > 0 ? "selected" : "all");
      setDraft(initial);
      return;
    }
    if (isTemplateKey(templateKey)) {
      // project templates target the project's own states; wait for them
      if (projectId && !states) return;
      setDraft(buildTemplateDraft(templateKey, states, t));
      return;
    }
    setDraft(emptyDraft());
  }, [draft, ruleId, rule, templateKey, projectId, states, t]);

  const pickerProjectId = projectId ?? (draft?.project_ids.length === 1 ? draft.project_ids[0] : undefined);
  const catalogSmartValues = catalog?.smart_values;
  const installationRepositories = getInstallation(workspaceSlug)?.installation?.repositories;
  const editorContext = useMemo<TAutomationEditorContext>(
    () => ({
      workspaceSlug,
      scope,
      pickerProjectId,
      disabled: !canEdit,
      smartValues: catalogSmartValues?.length ? catalogSmartValues : DEFAULT_SMART_VALUES,
      repositories: (installationRepositories ?? []).map((repository) => repository.full_name),
    }),
    [workspaceSlug, scope, pickerProjectId, canEdit, catalogSmartValues, installationRepositories]
  );

  const handleChange = (changes: Partial<TRuleDraft>) => {
    setDraft((current) => (current ? { ...current, ...changes } : current));
    // an edited section loses its stale error
    setErrors((current) => {
      const next = { ...current };
      Object.keys(changes).forEach((key) => {
        Object.keys(next).forEach((errorKey) => {
          if (errorKey === key || errorKey.startsWith(`${key}.`)) delete next[errorKey];
        });
      });
      return next;
    });
  };

  const handleSave = async () => {
    if (!draft || !catalog) return;
    const validation = validateDraft(draft, catalog, t);
    if (projectMode === "selected" && scope === "workspace" && draft.project_ids.length === 0)
      validation.project_ids = t("automation_rules.validation.projects_required");
    setErrors(validation);
    if (Object.keys(validation).length > 0) {
      setToast({ type: "error", title: t("toast.error"), message: t("automation_rules.validation.fix_errors") });
      return;
    }
    setIsSaving(true);
    try {
      const payload = draftToPayload(draft, scope, catalog);
      if (ruleId) await updateRule(scopeRef, ruleId, payload);
      else await createRule(scopeRef, payload);
      setToast({
        type: "success",
        title: t("toast.success"),
        message: t(ruleId ? "automation_rules.toasts.updated" : "automation_rules.toasts.created"),
      });
      router.push(basePath);
    } catch (error) {
      const serverErrors = groupServerErrors(error);
      setErrors(serverErrors);
      setToast({
        type: "error",
        title: t("toast.error"),
        message: serverErrors.non_field_errors ?? t("automation_rules.toasts.save_error"),
      });
    } finally {
      setIsSaving(false);
    }
  };

  const title = ruleId
    ? (rule?.name ?? t("automation_rules.editor.edit_title"))
    : t("automation_rules.editor.new_title");

  if (catalogError || ruleError)
    return (
      <div className="flex flex-col gap-3">
        <p className="text-body-xs-regular text-danger-primary">{t("automation_rules.editor.load_error")}</p>
        <div>
          <Link href={basePath} className="text-body-xs-medium text-accent-primary hover:underline">
            {t("automation_rules.editor.back")}
          </Link>
        </div>
      </div>
    );

  if (!draft || !catalog)
    return (
      <Loader className="flex flex-col gap-3">
        <Loader.Item height="48px" />
        <Loader.Item height="160px" />
        <Loader.Item height="120px" />
        <Loader.Item height="160px" />
      </Loader>
    );

  const runAsOptions: { id: TAutomationRunAs; label: string }[] = [
    { id: "automation", label: t("automation_rules.editor.run_as_automation") },
    { id: "owner", label: t("automation_rules.editor.run_as_owner") },
  ];
  // other fields of the server's answer ("project_ids", unknown keys) show at the top
  const sectionKeys = ["name", "description", "trigger", "conditions", "actions", "project_ids"];
  const otherErrors = Object.entries(errors)
    .filter(([key]) => !sectionKeys.some((section) => key === section || key.startsWith(`${section}.`)))
    .map(([, message]) => message);

  return (
    <AutomationEditorContext.Provider value={editorContext}>
      <div className="flex w-full flex-col gap-5 pb-10">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="flex min-w-0 items-center gap-2">
            <Link
              href={basePath}
              aria-label={t("automation_rules.editor.back")}
              className="grid size-7 shrink-0 place-items-center rounded-md text-secondary hover:bg-layer-1"
            >
              <ArrowLeftOutline className="size-4" />
            </Link>
            <h3 className="truncate text-h4-medium text-primary">{title}</h3>
          </div>
          {canEdit && (
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="md"
                stretch="auto"
                onClick={() => router.push(basePath)}
                label={t("common.cancel")}
              />
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                loading={isSaving}
                onClick={() => void handleSave()}
                label={t("automation_rules.editor.save")}
              />
            </div>
          )}
        </div>
        {otherErrors.length > 0 && (
          <div className="rounded-md border border-danger-strong bg-danger-subtle px-3 py-2 text-body-xs-regular text-danger-primary">
            {otherErrors.map((message) => (
              <p key={message}>{message}</p>
            ))}
          </div>
        )}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="flex min-w-0 flex-col">
            <AutomationTriggerSection draft={draft} catalog={catalog} onChange={handleChange} errors={errors} />
            <AutomationFlowConnector />
            <AutomationConditionsSection draft={draft} catalog={catalog} onChange={handleChange} errors={errors} />
            <AutomationFlowConnector />
            <AutomationActionsSection draft={draft} catalog={catalog} onChange={handleChange} errors={errors} />
          </div>
          <aside className="flex flex-col gap-4 self-start rounded-lg border border-subtle bg-layer-2 p-4 lg:sticky lg:top-4">
            <InputField
              size="lg"
              orientation="vertical"
              label={t("automation_rules.editor.name")}
              required
              name="name"
              value={draft.name}
              disabled={!canEdit}
              placeholder={t("automation_rules.editor.name_placeholder")}
              error={errors.name}
              onChange={(event) => handleChange({ name: event.target.value })}
            />
            <TextAreaField
              size="lg"
              autoResize
              maxRows={6}
              label={t("automation_rules.editor.description")}
              name="description"
              value={draft.description}
              disabled={!canEdit}
              placeholder={t("automation_rules.editor.description_placeholder")}
              error={errors.description}
              onChange={(event) => handleChange({ description: event.target.value })}
            />
            {scope === "workspace" && (
              <div className="flex flex-col gap-1.5">
                <span className="text-caption-md-medium text-secondary">
                  {t("automations.global_automations.project_select.label")}
                </span>
                <AutomationOptionSelect
                  options={[
                    { id: "all", label: t("automations.global_automations.project_select.all_projects.label") },
                    {
                      id: "selected",
                      label: t("automations.global_automations.project_select.select_projects.label"),
                    },
                  ]}
                  value={projectMode}
                  disabled={!canEdit}
                  onChange={(mode) => {
                    setProjectMode(mode as "all" | "selected");
                    if (mode === "all") handleChange({ project_ids: [] });
                  }}
                  placeholder={t("automations.global_automations.project_select.label")}
                />
                {projectMode === "selected" && (
                  <ProjectSelect
                    multiple
                    projectList="all"
                    value={draft.project_ids}
                    onChange={(ids) => handleChange({ project_ids: ids })}
                    variant="select-lg"
                    disabled={!canEdit}
                    placeholder={t("automations.global_automations.project_select.select_projects.placeholder")}
                  />
                )}
                <p className="text-caption-md-regular text-tertiary">
                  {projectMode === "all"
                    ? t("automations.global_automations.project_select.all_projects.description")
                    : t("automation_rules.editor.single_project_hint")}
                </p>
                {errors.project_ids && (
                  <p className="text-caption-md-regular text-danger-primary">{errors.project_ids}</p>
                )}
              </div>
            )}
            <div className="flex flex-col gap-4 border-t border-subtle pt-4">
              <SettingRow
                title={t("automation_rules.editor.enabled")}
                description={t("automation_rules.editor.enabled_description")}
                control={
                  <Switch
                    size="md"
                    checked={draft.is_enabled}
                    disabled={!canEdit}
                    aria-label={t("automation_rules.editor.enabled")}
                    onCheckedChange={(checked) => handleChange({ is_enabled: checked })}
                  />
                }
              />
              <SettingRow
                title={t("automation_rules.editor.allow_automation_triggers")}
                description={t("automation_rules.editor.allow_automation_triggers_description")}
                control={
                  <Switch
                    size="md"
                    checked={draft.allow_automation_triggers}
                    disabled={!canEdit}
                    aria-label={t("automation_rules.editor.allow_automation_triggers")}
                    onCheckedChange={(checked) => handleChange({ allow_automation_triggers: checked })}
                  />
                }
              />
              <div className="flex flex-col gap-1.5">
                <span className="text-body-xs-medium text-primary">{t("automation_rules.editor.run_as")}</span>
                <AutomationOptionSelect
                  options={runAsOptions}
                  value={draft.run_as}
                  disabled={!canEdit}
                  onChange={(value) => handleChange({ run_as: value as TAutomationRunAs })}
                  placeholder={t("automation_rules.editor.run_as")}
                />
                <p className="text-caption-md-regular text-tertiary">
                  {t(`automation_rules.editor.run_as_${draft.run_as}_description`)}
                </p>
              </div>
            </div>
          </aside>
        </div>
        {ruleId && (
          <section className="flex flex-col gap-3">
            <h4 className="text-h5-medium text-primary">{t("automation_rules.editor.recent_runs")}</h4>
            <AutomationRunLog scopeRef={scopeRef} ruleId={ruleId} />
          </section>
        )}
      </div>
    </AutomationEditorContext.Provider>
  );
});
