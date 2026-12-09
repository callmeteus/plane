/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import { Switch } from "@makeplane/propel/components/switch";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import {
  ChevronDownOutline,
  ChevronUpOutline,
  CopyOutline,
  DeleteOutline,
  EditOutline,
  MoreHorizontalOutline,
} from "@makeplane/propel/icons";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TAutomationRule } from "@plane/types";
import { calculateTimeAgo, renderFormattedDate, renderFormattedTime } from "@plane/utils";
// hooks
import { useAutomation } from "@/hooks/store/use-automation";
import { useAppRouter } from "@/hooks/use-app-router";
import type { TAutomationScopeRef } from "@/store/automation.store";
// local imports
import { triggerSummary } from "./helpers";
import { AutomationRunStatusBadge } from "./run-status-badge";

type TRowProps = {
  rule: TAutomationRule;
  index: number;
  count: number;
  scopeRef: TAutomationScopeRef;
  basePath: string;
  canEdit: boolean;
  onMove: (index: number, offset: -1 | 1) => void;
};

const RuleRow = observer(function RuleRow(props: TRowProps) {
  const { rule, index, count, scopeRef, basePath, canEdit, onMove } = props;
  const { t, currentLocale } = useTranslation();
  const router = useAppRouter();
  const { updateRule, duplicateRule, deleteRule } = useAutomation();
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const editHref = `${basePath}/${rule.id}`;

  const showError = (message: string) => setToast({ type: "error", title: t("toast.error"), message });

  const handleToggle = async (checked: boolean) => {
    try {
      await updateRule(scopeRef, rule.id, { is_enabled: checked });
    } catch {
      showError(t("automation_rules.toasts.update_error"));
    }
  };

  const handleDuplicate = async () => {
    try {
      await duplicateRule(scopeRef, rule.id);
      setToast({ type: "success", title: t("toast.success"), message: t("automation_rules.toasts.duplicated") });
    } catch {
      showError(t("automation_rules.toasts.duplicate_error"));
    }
  };

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deleteRule(scopeRef, rule.id);
      setIsDeleteOpen(false);
      setToast({ type: "success", title: t("toast.success"), message: t("automation_rules.toasts.deleted") });
    } catch {
      showError(t("automation_rules.toasts.delete_error"));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <li className="flex flex-col gap-3 border-b border-subtle px-4 py-3 last:border-b-0 md:flex-row md:items-center">
      <ConfirmDialog
        isOpen={isDeleteOpen}
        handleClose={() => setIsDeleteOpen(false)}
        handleSubmit={handleDelete}
        isSubmitting={isDeleting}
        title={t("automation_rules.delete.title")}
        content={t("automation_rules.delete.content", { name: rule.name })}
      />
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <div className="pt-0.5">
          <Switch
            size="md"
            checked={rule.is_enabled}
            disabled={!canEdit}
            aria-label={t("automation_rules.list.enabled")}
            onCheckedChange={(checked) => void handleToggle(checked)}
          />
        </div>
        <div className="flex min-w-0 flex-col gap-0.5">
          <Link href={editHref} className="truncate text-body-sm-medium text-primary hover:underline">
            {rule.name}
          </Link>
          <span className="truncate text-caption-md-regular text-tertiary">
            {triggerSummary(t, rule, currentLocale)}
            {" · "}
            {t("automation_rules.list.actions_count", { count: rule.actions?.length ?? 0 })}
          </span>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-3 pl-11 md:pl-0">
        <div className="flex min-w-36 flex-col items-start gap-0.5 md:items-end">
          {rule.last_run_status && rule.last_run_at ? (
            <div className="flex items-center gap-2">
              <AutomationRunStatusBadge status={rule.last_run_status} />
              <Tooltip label={`${renderFormattedDate(rule.last_run_at)}, ${renderFormattedTime(rule.last_run_at)}`}>
                <span className="text-caption-md-regular text-tertiary">{calculateTimeAgo(rule.last_run_at)}</span>
              </Tooltip>
            </div>
          ) : (
            <span className="text-caption-md-regular text-tertiary">{t("automation_rules.list.never_run")}</span>
          )}
          {/* "Never run" already covers zero */}
          {(rule.run_count ?? 0) > 0 && (
            <span className="text-caption-md-regular text-tertiary">
              {t("automation_rules.list.run_count", { count: rule.run_count })}
            </span>
          )}
        </div>
        {canEdit && (
          <div className="flex items-center">
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("automation_rules.list.move_up")}
              disabled={index === 0}
              onClick={() => onMove(index, -1)}
              icon={<Icon icon={ChevronUpOutline} />}
            />
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("automation_rules.list.move_down")}
              disabled={index === count - 1}
              onClick={() => onMove(index, 1)}
              icon={<Icon icon={ChevronDownOutline} />}
            />
            <Menu>
              <MenuTrigger
                render={
                  <IconButton
                    variant="ghost"
                    size="sm"
                    aria-label={t("aria_labels.common.more_actions")}
                    icon={<Icon icon={MoreHorizontalOutline} />}
                  />
                }
              />
              <MenuContent side="bottom" align="end">
                <MenuItem
                  icon={<Icon icon={EditOutline} />}
                  label={t("common.actions.edit")}
                  onClick={() => router.push(editHref)}
                />
                <MenuItem
                  icon={<Icon icon={CopyOutline} />}
                  label={t("automation_rules.list.duplicate")}
                  onClick={() => void handleDuplicate()}
                />
                <MenuSeparator />
                <MenuItem
                  variant="danger"
                  icon={<Icon icon={DeleteOutline} />}
                  label={t("common.actions.delete")}
                  onClick={() => setIsDeleteOpen(true)}
                />
              </MenuContent>
            </Menu>
          </div>
        )}
      </div>
    </li>
  );
});

type Props = {
  rules: TAutomationRule[];
  scopeRef: TAutomationScopeRef;
  basePath: string;
  canEdit: boolean;
};

/** Rules in evaluation order, with enable switch, last run, reorder and the edit / duplicate / delete menu. */
export const AutomationRulesList = observer(function AutomationRulesList(props: Props) {
  const { rules, scopeRef, basePath, canEdit } = props;
  const { t } = useTranslation();
  const { reorderRules } = useAutomation();

  const handleMove = async (index: number, offset: -1 | 1) => {
    const target = index + offset;
    if (target < 0 || target >= rules.length) return;
    const ids = rules.map((rule) => rule.id);
    [ids[index], ids[target]] = [ids[target], ids[index]];
    try {
      await reorderRules(scopeRef, ids);
    } catch {
      setToast({ type: "error", title: t("toast.error"), message: t("automation_rules.toasts.reorder_error") });
    }
  };

  return (
    <ul className="overflow-hidden rounded-lg border border-subtle bg-layer-2">
      {rules.map((rule, index) => (
        <RuleRow
          key={rule.id}
          rule={rule}
          index={index}
          count={rules.length}
          scopeRef={scopeRef}
          basePath={basePath}
          canEdit={canEdit}
          onMove={(position, offset) => void handleMove(position, offset)}
        />
      ))}
    </ul>
  );
});
