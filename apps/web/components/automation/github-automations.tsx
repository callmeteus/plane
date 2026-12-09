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
import { Switch } from "@makeplane/propel/components/switch";
import { AddOutline, ChevronDownOutline, ChevronUpOutline, DeleteOutline, Github } from "@makeplane/propel/icons";
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import type {
  IState,
  TProjectGitHubAutomation,
  TProjectGitHubAutomationPayload,
  TProjectGitHubAutomationsResponse,
} from "@plane/types";
// components
import { SettingsBoxedControlItem } from "@/components/settings/boxed-control-item";
// hooks
import { useProjectState } from "@/hooks/store/use-project-state";
import { useUserPermissions } from "@/hooks/store/user";
// services
import { WorkspaceGitHubService } from "@/services/workspace-github.service";
// local imports
import { GitHubAutomationRule } from "./github-automation-rule";

const githubService = new WorkspaceGitHubService();

type TDraft = TProjectGitHubAutomationPayload & { key: string };

type Props = {
  workspaceSlug: string;
  projectId: string;
};

const newDraft = (data: Partial<TProjectGitHubAutomationPayload> = {}): TDraft => ({
  key: `${Date.now()}-${Math.random()}`,
  name: "",
  is_enabled: true,
  trigger: "pull_request_opened",
  from_state_ids: [],
  from_state_groups: [],
  to_state_id: "",
  ...data,
});

/** Project settings → Automations → GitHub: rules that move work items when something happens on GitHub. */
export const GitHubAutomations = observer(function GitHubAutomations(props: Props) {
  const { workspaceSlug, projectId } = props;
  // states
  const [drafts, setDrafts] = useState<TDraft[]>([]);
  const [savingDraft, setSavingDraft] = useState<string | null>(null);
  // hooks
  const { t } = useTranslation();
  const { getProjectStates } = useProjectState();
  const { allowPermissions } = useUserPermissions();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.PROJECT, workspaceSlug, projectId);
  const isWorkspaceAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE, workspaceSlug);
  const states: IState[] = getProjectStates(projectId) ?? [];
  const swrKey = `PROJECT_GITHUB_AUTOMATIONS_${projectId}`;
  const { data, mutate, isLoading } = useSWR<TProjectGitHubAutomationsResponse>(
    swrKey,
    () => githubService.fetchProjectAutomations(workspaceSlug, projectId),
    { revalidateOnFocus: false }
  );
  const rules = data?.automations ?? [];

  const showError = () =>
    setToast({
      type: "error",
      title: t("toast.error"),
      message: t("project_settings.automations.github.toasts.error"),
    });

  const setRules = (next: TProjectGitHubAutomation[]) =>
    mutate((current) => (current ? { ...current, automations: next } : current), { revalidate: false });

  const handleUpdate = async (rule: TProjectGitHubAutomation, changes: Partial<TProjectGitHubAutomationPayload>) => {
    const previous = rules;
    await setRules(rules.map((item) => (item.id === rule.id ? { ...item, ...changes } : item)));
    try {
      const updated = await githubService.updateProjectAutomation(workspaceSlug, projectId, rule.id, changes);
      await setRules(previous.map((item) => (item.id === rule.id ? updated : item)));
    } catch {
      await setRules(previous);
      showError();
    }
  };

  const handleDelete = async (rule: TProjectGitHubAutomation) => {
    const previous = rules;
    await setRules(rules.filter((item) => item.id !== rule.id));
    try {
      await githubService.deleteProjectAutomation(workspaceSlug, projectId, rule.id);
    } catch {
      await setRules(previous);
      showError();
    }
  };

  const handleMove = async (index: number, offset: -1 | 1) => {
    const target = index + offset;
    if (target < 0 || target >= rules.length) return;
    const previous = rules;
    const next = [...rules];
    [next[index], next[target]] = [next[target], next[index]];
    await setRules(next);
    try {
      const ordered = await githubService.reorderProjectAutomations(
        workspaceSlug,
        projectId,
        next.map((rule) => rule.id)
      );
      await setRules(ordered);
    } catch {
      await setRules(previous);
      showError();
    }
  };

  const handleSaveDraft = async (draft: TDraft) => {
    if (!draft.to_state_id) {
      setToast({
        type: "error",
        title: t("toast.error"),
        message: t("project_settings.automations.github.errors.target_required"),
      });
      return;
    }
    setSavingDraft(draft.key);
    try {
      const { key: _key, ...payload } = draft;
      const created = await githubService.createProjectAutomation(workspaceSlug, projectId, payload);
      await setRules([...rules, created]);
      setDrafts((current) => current.filter((item) => item.key !== draft.key));
    } catch {
      showError();
    } finally {
      setSavingDraft(null);
    }
  };

  const updateDraft = (key: string, changes: Partial<TProjectGitHubAutomationPayload>) =>
    setDrafts((current) => current.map((item) => (item.key === key ? { ...item, ...changes } : item)));

  const addDraft = (prefill?: Partial<TProjectGitHubAutomationPayload>) =>
    setDrafts((current) => [...current, newDraft(prefill)]);

  // Quick-add suggestions (they only pre-fill a new rule)
  const firstStarted = states.find((state) => state.group === "started");
  const firstCompleted = states.find((state) => state.group === "completed");
  const suggestions: { key: string; label: string; data: Partial<TProjectGitHubAutomationPayload> }[] = [];
  if (firstStarted)
    suggestions.push({
      key: "opened",
      label: t("project_settings.automations.github.suggestions.opened", { state: firstStarted.name }),
      data: {
        trigger: "pull_request_opened",
        from_state_groups: ["backlog", "unstarted"],
        to_state_id: firstStarted.id,
      },
    });
  if (firstCompleted)
    suggestions.push({
      key: "merged",
      label: t("project_settings.automations.github.suggestions.merged", { state: firstCompleted.name }),
      data: {
        trigger: "pull_request_merged",
        from_state_groups: ["backlog", "unstarted", "started"],
        to_state_id: firstCompleted.id,
      },
    });

  return (
    <SettingsBoxedControlItem
      icon={<Github className="size-5 text-primary" />}
      title={t("project_settings.automations.github.title")}
      description={t("project_settings.automations.github.description")}
      control={
        isAdmin ? (
          <Button
            variant="secondary"
            size="md"
            stretch="auto"
            icon={<AddOutline className="size-3.5" />}
            onClick={() => addDraft()}
            label={t("project_settings.automations.github.add_rule")}
          />
        ) : undefined
      }
      footer={
        <div className="flex flex-col gap-3 py-1">
          {data && !data.is_connected && (
            <div className="flex flex-col gap-1 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-body-xs-regular text-secondary sm:flex-row sm:items-center sm:justify-between">
              <span>{t("project_settings.automations.github.not_connected")}</span>
              {isWorkspaceAdmin && (
                <Link
                  href={`/${workspaceSlug}/settings/github`}
                  className="shrink-0 text-body-xs-medium text-accent-primary hover:underline"
                >
                  {t("project_settings.automations.github.open_github_settings")}
                </Link>
              )}
            </div>
          )}
          {isLoading && !data ? (
            <Loader className="flex flex-col gap-2">
              <Loader.Item height="56px" />
              <Loader.Item height="56px" />
            </Loader>
          ) : (
            <>
              {(rules.length > 0 || drafts.length > 0) && (
                <p className="text-caption-md-regular text-tertiary">
                  {t("project_settings.automations.github.first_match")}
                </p>
              )}
              {rules.map((rule, index) => (
                <GitHubAutomationRule
                  key={rule.id}
                  value={rule}
                  states={states}
                  disabled={!isAdmin}
                  onChange={(changes) => void handleUpdate(rule, changes)}
                  leading={
                    <Switch
                      size="sm"
                      checked={rule.is_enabled}
                      onCheckedChange={(checked) => void handleUpdate(rule, { is_enabled: checked })}
                      disabled={!isAdmin}
                      aria-label={t("project_settings.automations.github.enabled")}
                    />
                  }
                  actions={
                    isAdmin ? (
                      <>
                        <IconButton
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={t("project_settings.automations.github.move_up")}
                          disabled={index === 0}
                          onClick={() => void handleMove(index, -1)}
                          icon={<Icon icon={ChevronUpOutline} />}
                        />
                        <IconButton
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={t("project_settings.automations.github.move_down")}
                          disabled={index === rules.length - 1}
                          onClick={() => void handleMove(index, 1)}
                          icon={<Icon icon={ChevronDownOutline} />}
                        />
                        <IconButton
                          type="button"
                          variant="ghost"
                          size="sm"
                          aria-label={t("project_settings.automations.github.delete")}
                          onClick={() => void handleDelete(rule)}
                          icon={<Icon icon={DeleteOutline} />}
                        />
                      </>
                    ) : undefined
                  }
                />
              ))}
              {drafts.map((draft) => (
                <GitHubAutomationRule
                  key={draft.key}
                  value={draft}
                  states={states}
                  disabled={!isAdmin}
                  onChange={(changes) => updateDraft(draft.key, changes)}
                  actions={
                    <>
                      <Button
                        variant="ghost"
                        size="sm"
                        stretch="auto"
                        onClick={() => setDrafts((current) => current.filter((item) => item.key !== draft.key))}
                        label={t("common.cancel")}
                      />
                      <Button
                        variant="primary"
                        size="sm"
                        stretch="auto"
                        loading={savingDraft === draft.key}
                        onClick={() => void handleSaveDraft(draft)}
                        label={t("save")}
                      />
                    </>
                  }
                />
              ))}
              {rules.length === 0 && drafts.length === 0 && (
                <div className="flex flex-col gap-2">
                  <p className="text-body-xs-regular text-tertiary">{t("project_settings.automations.github.empty")}</p>
                  {isAdmin && suggestions.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-caption-md-medium text-secondary">
                        {t("project_settings.automations.github.suggestions.title")}
                      </span>
                      {suggestions.map((suggestion) => (
                        <Button
                          key={suggestion.key}
                          variant="tertiary"
                          size="sm"
                          stretch="auto"
                          icon={<AddOutline className="size-3" />}
                          onClick={() => addDraft(suggestion.data)}
                          label={suggestion.label}
                        />
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      }
    />
  );
});
