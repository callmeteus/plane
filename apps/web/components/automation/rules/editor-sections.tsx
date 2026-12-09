/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tab, Tabs, TabsList } from "@makeplane/propel/components/tabs";
import {
  AddOutline,
  ChevronDownOutline,
  ChevronUpOutline,
  ClockOutline,
  CloseOutline,
  FilterOutline,
  Github,
  PlayOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import type {
  TAutomationActionType,
  TAutomationCatalog,
  TAutomationConditionField,
  TAutomationConditionOperator,
  TAutomationTriggerGroup,
  TAutomationTriggerType,
} from "@plane/types";
import { cn } from "@plane/utils";
// local imports
import { AutomationConfigFields } from "./config-fields";
import { useAutomationEditor } from "./editor-context";
import type { TActionDraft, TConditionDraft, TRuleDraft } from "./helpers";
import {
  TRIGGER_GROUP_ORDER,
  buildDefaultConfig,
  getOperatorKind,
  isConditionFieldAvailable,
  isListKind,
  newKey,
  triggerLabel,
} from "./helpers";
import type { TAutomationOption } from "./option-select";
import { AutomationOptionSelect } from "./option-select";
import { AutomationValueInput } from "./value-input";

const GROUP_ICONS: Record<TAutomationTriggerGroup, ReactNode> = {
  work_item: <WorkItemsOutline className="size-3.5" />,
  schedule: <ClockOutline className="size-3.5" />,
  manual: <PlayOutline className="size-3.5" />,
  github: <Github className="size-3.5" />,
};

/** One step of the When → If → Then flow. */
export function AutomationFlowCard(props: {
  step: string;
  title: string;
  description?: string;
  error?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  const { step, title, description, error, children, action } = props;
  return (
    <section
      className={cn(
        "flex flex-col gap-4 rounded-lg border bg-layer-2 p-4",
        error ? "border-danger-strong" : "border-subtle"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className="grid h-6 shrink-0 place-items-center rounded-md bg-accent-subtle px-2 text-caption-md-medium text-accent-primary">
            {step}
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h4 className="text-body-sm-medium text-primary">{title}</h4>
            {description && <p className="text-caption-md-regular text-tertiary">{description}</p>}
          </div>
        </div>
        {action}
      </div>
      {children}
      {error && <p className="text-caption-md-regular text-danger-primary">{error}</p>}
    </section>
  );
}

/** The arrow between two flow cards. */
export function AutomationFlowConnector() {
  return <div className="mx-auto h-5 w-px bg-layer-3" aria-hidden />;
}

type TSectionProps = {
  draft: TRuleDraft;
  catalog: TAutomationCatalog;
  onChange: (changes: Partial<TRuleDraft>) => void;
  errors: Record<string, string>;
};

export const AutomationTriggerSection = observer(function AutomationTriggerSection(props: TSectionProps) {
  const { draft, catalog, onChange, errors } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  // known groups in their order, then any group this client doesn't know yet
  const triggers = [
    ...TRIGGER_GROUP_ORDER.flatMap((group) => catalog.triggers.filter((trigger) => trigger.group === group)),
    ...catalog.triggers.filter((trigger) => !TRIGGER_GROUP_ORDER.includes(trigger.group)),
  ];
  const groupOf = new Map(triggers.map((trigger) => [trigger.type as string, trigger.group]));
  const options: TAutomationOption[] = triggers.map((trigger) => ({
    id: trigger.type,
    label: triggerLabel(t, trigger.type),
    icon: GROUP_ICONS[trigger.group],
  }));
  const selected = catalog.triggers.find((trigger) => trigger.type === draft.trigger.type);

  const handleTypeChange = (type: string) => {
    const definition = catalog.triggers.find((trigger) => trigger.type === type);
    onChange({
      trigger: { type: type as TAutomationTriggerType, config: buildDefaultConfig(definition?.config_fields) },
      // conditions that only exist for GitHub triggers go away with them
      conditions: {
        ...draft.conditions,
        items: draft.conditions.items.filter((item) => !item.field || isConditionFieldAvailable(item.field, type)),
      },
    });
  };

  return (
    <AutomationFlowCard
      step={t("automation_rules.editor.when")}
      title={t("automation_rules.editor.trigger_title")}
      description={t("automation_rules.editor.trigger_description")}
      error={errors.trigger}
    >
      <AutomationOptionSelect
        options={options}
        value={draft.trigger.type || null}
        onChange={handleTypeChange}
        disabled={disabled}
        showSearch
        getGroup={(option) => {
          const group = groupOf.get(option.id);
          return group ? t(`automation_rules.trigger_groups.${group}`) : undefined;
        }}
        placeholder={t("automation_rules.editor.choose_trigger")}
      />
      {selected && (
        <>
          <p className="text-caption-md-regular text-tertiary">
            {t(`automation_rules.trigger_descriptions.${selected.type}`)}
          </p>
          <AutomationConfigFields
            section="trigger"
            fields={selected.config_fields}
            config={draft.trigger.config}
            onChange={(config) => onChange({ trigger: { ...draft.trigger, config } })}
          />
        </>
      )}
    </AutomationFlowCard>
  );
});

const ConditionRow = observer(function ConditionRow(props: {
  item: TConditionDraft;
  catalog: TAutomationCatalog;
  triggerType: string;
  error?: string;
  onChange: (item: TConditionDraft) => void;
  onRemove: () => void;
}) {
  const { item, catalog, triggerType, error, onChange, onRemove } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const fieldOptions: TAutomationOption[] = catalog.conditions
    .filter((condition) => isConditionFieldAvailable(condition.field, triggerType))
    .map((condition) => ({ id: condition.field, label: t(`automation_rules.condition_fields.${condition.field}`) }));
  const definition = catalog.conditions.find((condition) => condition.field === item.field);
  const operatorOptions: TAutomationOption[] = (definition?.operators ?? []).map((operator) => ({
    id: operator.operator,
    label: t(`automation_rules.operators.${operator.operator}`),
  }));
  const kind = getOperatorKind(catalog, item.field, item.operator);

  const handleFieldChange = (field: string) => {
    const next = catalog.conditions.find((condition) => condition.field === field);
    const operator = next?.operators[0];
    onChange({
      ...item,
      field: field as TAutomationConditionField,
      operator: operator?.operator ?? "",
      value: operator && isListKind(operator.value) ? [] : undefined,
    });
  };

  const handleOperatorChange = (operator: string) => {
    const nextKind = getOperatorKind(catalog, item.field, operator as TAutomationConditionOperator);
    // keep the value when the new operator takes the same kind (e.g. "in" → "not in")
    const keep = nextKind === kind;
    onChange({
      ...item,
      operator: operator as TAutomationConditionOperator,
      value: keep ? item.value : nextKind && isListKind(nextKind) ? [] : undefined,
    });
  };

  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-1 p-2 md:flex-row md:items-start">
        <div className="grid min-w-0 flex-1 grid-cols-1 gap-2 md:grid-cols-[minmax(0,10rem)_minmax(0,10rem)_minmax(0,1fr)]">
          <AutomationOptionSelect
            options={fieldOptions}
            value={item.field || null}
            onChange={handleFieldChange}
            disabled={disabled}
            placeholder={t("automation_rules.editor.choose_field")}
          />
          <AutomationOptionSelect
            options={operatorOptions}
            value={item.operator || null}
            onChange={handleOperatorChange}
            disabled={disabled || !item.field}
            placeholder={t("automation_rules.editor.choose_operator")}
          />
          {kind && kind !== "none" && (
            <AutomationValueInput
              kind={kind}
              fieldKey={item.field}
              multiple={isListKind(kind)}
              value={item.value}
              onChange={(value) => onChange({ ...item, value: value as TConditionDraft["value"] })}
            />
          )}
        </div>
        {!disabled && (
          <IconButton
            type="button"
            variant="ghost"
            size="sm"
            aria-label={t("automation_rules.editor.remove_condition")}
            onClick={onRemove}
            icon={<Icon icon={CloseOutline} />}
          />
        )}
      </div>
      {error && <p className="text-caption-md-regular text-danger-primary">{error}</p>}
    </div>
  );
});

export const AutomationConditionsSection = observer(function AutomationConditionsSection(props: TSectionProps) {
  const { draft, catalog, onChange, errors } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const { items, match } = draft.conditions;

  const setItems = (next: TConditionDraft[]) => onChange({ conditions: { ...draft.conditions, items: next } });

  return (
    <AutomationFlowCard
      step={t("automation_rules.editor.if")}
      title={t("automation_rules.editor.conditions_title")}
      description={t("automation_rules.editor.conditions_description")}
      error={errors.conditions}
      action={
        items.length > 1 ? (
          <Tabs
            variant="contained"
            stretch="auto"
            value={match}
            onValueChange={(value) => onChange({ conditions: { ...draft.conditions, match: value as "all" | "any" } })}
          >
            <TabsList aria-label={t("automation_rules.editor.match_label")}>
              <Tab value="all" label={t("automation_rules.editor.match_all")} disabled={disabled} />
              <Tab value="any" label={t("automation_rules.editor.match_any")} disabled={disabled} />
            </TabsList>
          </Tabs>
        ) : undefined
      }
    >
      {items.length === 0 && (
        <p className="flex items-center gap-2 text-caption-md-regular text-tertiary">
          <FilterOutline className="size-3.5" />
          {t("automation_rules.editor.no_conditions")}
        </p>
      )}
      {items.map((item, index) => (
        <ConditionRow
          key={item.key}
          item={item}
          catalog={catalog}
          triggerType={draft.trigger.type}
          error={errors[`conditions.items.${index}`]}
          onChange={(next) => setItems(items.map((current) => (current.key === item.key ? next : current)))}
          onRemove={() => setItems(items.filter((current) => current.key !== item.key))}
        />
      ))}
      {!disabled && (
        <div>
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            icon={<AddOutline className="size-3.5" />}
            label={t("automation_rules.editor.add_condition")}
            onClick={() => setItems([...items, { key: newKey(), field: "", operator: "", value: undefined }])}
          />
        </div>
      )}
    </AutomationFlowCard>
  );
});

const ActionCard = observer(function ActionCard(props: {
  item: TActionDraft;
  index: number;
  count: number;
  catalog: TAutomationCatalog;
  error?: string;
  onChange: (item: TActionDraft) => void;
  onRemove: () => void;
  onMove: (offset: -1 | 1) => void;
}) {
  const { item, index, count, catalog, error, onChange, onRemove, onMove } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const options: TAutomationOption[] = catalog.actions.map((action) => ({
    id: action.type,
    label: t(`automation_rules.actions.${action.type}`),
  }));
  const definition = catalog.actions.find((action) => action.type === item.type);

  return (
    <div
      className={cn(
        "flex flex-col gap-3 rounded-md border bg-layer-1 p-3",
        error ? "border-danger-strong" : "border-subtle"
      )}
    >
      <div className="flex items-center gap-2">
        <span className="grid size-6 shrink-0 place-items-center rounded-full bg-layer-3 text-caption-md-medium text-secondary">
          {index + 1}
        </span>
        <AutomationOptionSelect
          className="flex-1"
          options={options}
          value={item.type || null}
          onChange={(type) => {
            const next = catalog.actions.find((action) => action.type === type);
            onChange({
              ...item,
              type: type as TAutomationActionType,
              config: buildDefaultConfig(next?.config_fields),
            });
          }}
          disabled={disabled}
          showSearch
          placeholder={t("automation_rules.editor.choose_action")}
        />
        {!disabled && (
          <div className="flex shrink-0 items-center">
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("automation_rules.editor.move_up")}
              disabled={index === 0}
              onClick={() => onMove(-1)}
              icon={<Icon icon={ChevronUpOutline} />}
            />
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("automation_rules.editor.move_down")}
              disabled={index === count - 1}
              onClick={() => onMove(1)}
              icon={<Icon icon={ChevronDownOutline} />}
            />
            <IconButton
              type="button"
              variant="ghost"
              size="sm"
              aria-label={t("automation_rules.editor.remove_action")}
              onClick={onRemove}
              icon={<Icon icon={CloseOutline} />}
            />
          </div>
        )}
      </div>
      {definition && (
        <div className="pl-8">
          <AutomationConfigFields
            section="action"
            actionType={item.type}
            fields={definition.config_fields}
            config={item.config}
            onChange={(config) => onChange({ ...item, config })}
          />
        </div>
      )}
      {error && <p className="text-caption-md-regular text-danger-primary">{error}</p>}
    </div>
  );
});

export const AutomationActionsSection = observer(function AutomationActionsSection(props: TSectionProps) {
  const { draft, catalog, onChange, errors } = props;
  const { t } = useTranslation();
  const { disabled } = useAutomationEditor();
  const items = draft.actions;

  const setItems = (next: TActionDraft[]) => onChange({ actions: next });

  const move = (index: number, offset: -1 | 1) => {
    const target = index + offset;
    if (target < 0 || target >= items.length) return;
    const next = [...items];
    [next[index], next[target]] = [next[target], next[index]];
    setItems(next);
  };

  return (
    <AutomationFlowCard
      step={t("automation_rules.editor.then")}
      title={t("automation_rules.editor.actions_title")}
      description={t("automation_rules.editor.actions_description")}
      error={errors.actions}
    >
      {items.map((item, index) => (
        <ActionCard
          key={item.key}
          item={item}
          index={index}
          count={items.length}
          catalog={catalog}
          error={errors[`actions.${index}`]}
          onChange={(next) => setItems(items.map((current) => (current.key === item.key ? next : current)))}
          onRemove={() => setItems(items.filter((current) => current.key !== item.key))}
          onMove={(offset) => move(index, offset)}
        />
      ))}
      {!disabled && (
        <div>
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            icon={<AddOutline className="size-3.5" />}
            label={t("automation_rules.editor.add_action")}
            onClick={() => setItems([...items, { key: newKey(), type: "", config: {} }])}
          />
        </div>
      )}
    </AutomationFlowCard>
  );
});
