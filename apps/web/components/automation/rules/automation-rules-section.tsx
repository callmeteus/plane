/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Tab, Tabs, TabsList, TabsPanel } from "@makeplane/propel/components/tabs";
import { AddOutline, TemplatesOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { Loader } from "@plane/blocks/skeleton";
// hooks
import { useAutomation } from "@/hooks/store/use-automation";
import { useAppRouter } from "@/hooks/use-app-router";
import type { TAutomationScopeRef } from "@/store/automation.store";
// local imports
import { AutomationRulesList } from "./rules-list";
import { AutomationRunLog } from "./run-log";
import { AutomationTemplatesGallery } from "./templates-gallery";

type Props = {
  scopeRef: TAutomationScopeRef;
  /** List route; the editor lives at `<basePath>/new` and `<basePath>/<ruleId>`. */
  basePath: string;
  canEdit: boolean;
};

/** Rules of a project or of the workspace: the list (with templates) and the run log, as tabs. */
export const AutomationRulesSection = observer(function AutomationRulesSection(props: Props) {
  const { scopeRef, basePath, canEdit } = props;
  const { t } = useTranslation();
  const [showTemplates, setShowTemplates] = useState(false);
  const router = useAppRouter();
  const { fetchRules, getRules } = useAutomation();
  const rules = getRules(scopeRef);
  const swrKey = `AUTOMATION_RULES_${scopeRef.projectId ? `project_${scopeRef.projectId}` : `workspace_${scopeRef.workspaceSlug}`}`;

  const { error } = useSWR(swrKey, () => fetchRules(scopeRef), { revalidateOnFocus: false });

  const newRuleHref = `${basePath}/new`;
  const isEmpty = rules !== undefined && rules.length === 0;

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h4 className="text-h5-medium text-primary">{t("automation_rules.section.title")}</h4>
        <p className="text-body-xs-regular text-tertiary">{t("automation_rules.section.description")}</p>
      </div>
      <Tabs variant="contained" stretch="auto" defaultValue="rules">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <TabsList aria-label={t("automation_rules.section.title")}>
            <Tab value="rules" label={t("automation_rules.section.rules_tab")} />
            <Tab value="runs" label={t("automation_rules.section.runs_tab")} />
          </TabsList>
          {canEdit && (
            <div className="flex items-center gap-2">
              {!isEmpty && (
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  icon={<TemplatesOutline className="size-3.5" />}
                  label={t("automation_rules.section.templates")}
                  onClick={() => setShowTemplates((value) => !value)}
                />
              )}
              <Button
                variant="primary"
                size="md"
                stretch="auto"
                icon={<AddOutline className="size-3.5" />}
                onClick={() => router.push(newRuleHref)}
                label={t("automation_rules.section.create")}
              />
            </div>
          )}
        </div>
        <TabsPanel value="rules">
          <div className="mt-3 flex flex-col gap-4">
            {canEdit && (showTemplates || isEmpty) && <AutomationTemplatesGallery newRuleHref={newRuleHref} />}
            {rules === undefined ? (
              error ? (
                <p className="text-body-xs-regular text-danger-primary">{t("automation_rules.section.load_error")}</p>
              ) : (
                <Loader className="flex flex-col gap-2">
                  <Loader.Item height="60px" />
                  <Loader.Item height="60px" />
                </Loader>
              )
            ) : rules.length === 0 ? (
              <p className="rounded-lg border border-dashed border-subtle px-4 py-6 text-center text-body-xs-regular text-tertiary">
                {t("automation_rules.section.empty")}
              </p>
            ) : (
              <>
                <p className="text-caption-md-regular text-tertiary">{t("automation_rules.section.order_hint")}</p>
                <AutomationRulesList rules={rules} scopeRef={scopeRef} basePath={basePath} canEdit={canEdit} />
              </>
            )}
          </div>
        </TabsPanel>
        <TabsPanel value="runs">
          <div className="mt-3">
            <AutomationRunLog scopeRef={scopeRef} getRuleHref={(ruleId) => `${basePath}/${ruleId}`} />
          </div>
        </TabsPanel>
      </Tabs>
    </section>
  );
});
