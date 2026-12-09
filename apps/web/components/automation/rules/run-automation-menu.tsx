/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { MenuItem, MenuSubmenu, MenuSubmenuContent, MenuSubmenuTrigger } from "@makeplane/propel/components/menu";
import { AutomationsOutline, PlayOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
// hooks
import { useAutomation } from "@/hooks/store/use-automation";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
};

/**
 * "Run automation" submenu of a work item's "…" menu: the enabled manual rules that apply to the
 * item. Loaded when the menu opens (its content only mounts then).
 */
export const RunAutomationMenu = observer(function RunAutomationMenu(props: Props) {
  const { workspaceSlug, projectId, issueId } = props;
  const { t } = useTranslation();
  const { fetchManualRules, runManualRule } = useAutomation();
  const [runningRuleId, setRunningRuleId] = useState<string | null>(null);

  const { data: rules, error } = useSWR(
    `AUTOMATION_MANUAL_RULES_${issueId}`,
    () => fetchManualRules(workspaceSlug, projectId, issueId),
    { revalidateOnFocus: false, dedupingInterval: 5000 }
  );

  const handleRun = async (ruleId: string) => {
    setRunningRuleId(ruleId);
    try {
      await runManualRule(workspaceSlug, projectId, issueId, ruleId);
      setToast({
        type: "success",
        title: t("automation_rules.manual.started_title"),
        message: t("automation_rules.manual.started"),
      });
    } catch {
      setToast({ type: "error", title: t("toast.error"), message: t("automation_rules.manual.error") });
    } finally {
      setRunningRuleId(null);
    }
  };

  return (
    <MenuSubmenu>
      <MenuSubmenuTrigger icon={<Icon icon={AutomationsOutline} />} label={t("automation_rules.manual.menu")} />
      <MenuSubmenuContent sizing="auto">
        {error ? (
          <MenuItem label={t("automation_rules.manual.load_error")} disabled />
        ) : !rules ? (
          <MenuItem label={t("automation_rules.manual.loading")} disabled />
        ) : rules.length === 0 ? (
          <MenuItem label={t("automation_rules.manual.empty")} disabled />
        ) : (
          rules.map((rule) => (
            <MenuItem
              key={rule.id}
              icon={<Icon icon={PlayOutline} />}
              label={rule.name}
              secondaryText={rule.scope === "workspace" ? t("automation_rules.manual.workspace_rule") : undefined}
              disabled={runningRuleId !== null}
              onClick={() => void handleRun(rule.id)}
            />
          ))
        )}
      </MenuSubmenuContent>
    </MenuSubmenu>
  );
});
