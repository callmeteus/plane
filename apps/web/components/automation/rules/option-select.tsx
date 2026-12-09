/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
// plane imports
import { Select } from "@plane/blocks/select";
import { cn } from "@plane/utils";

export type TAutomationOption = { id: string; label: string; icon?: ReactNode };

type TCommonProps = {
  options: TAutomationOption[];
  placeholder: string;
  disabled?: boolean;
  className?: string;
  showSearch?: boolean;
  /** Group heading of an option (e.g. trigger groups). */
  getGroup?: (option: TAutomationOption) => string | undefined;
  /** Multi only: a typed query that is not an option is added as a value on Enter. */
  allowCustom?: boolean;
};

type TProps = TCommonProps &
  (
    | { multiple: true; value: string[]; onChange: (value: string[]) => void }
    | { multiple?: false; value: string | null | undefined; onChange: (value: string) => void }
  );

const renderPlaceholder = (text: string) => <span className="truncate text-placeholder">{text}</span>;

/** A plain id/label select (single or multi) for the automation editor's fixed option lists. */
export function AutomationOptionSelect(props: TProps) {
  const { options, placeholder, disabled, className, showSearch, getGroup, allowCustom } = props;
  const byId = new Map(options.map((option) => [option.id, option]));
  const common = {
    getValues: () => options,
    getOptionValue: (option: TAutomationOption) => option.id,
    getOptionLabel: (option: TAutomationOption) => option.label,
    getOptionIcon: (option: TAutomationOption) => option.icon,
    getOptionGroup: getGroup,
    showSearch: showSearch ?? options.length > 8,
    pinSelected: false,
    disabled,
    placeholder,
  };

  if (props.multiple) {
    const { value, onChange } = props;
    // values that are not options (e.g. a repository typed by hand) still show and can be removed
    const selected = value.map((id) => byId.get(id) ?? { id, label: id });
    const allOptions = [...options, ...selected.filter((option) => !byId.has(option.id))];
    return (
      <div className={cn("w-full min-w-0", className)}>
        <Select<TAutomationOption>
          {...common}
          showSearch={allowCustom ? true : common.showSearch}
          getValues={() => allOptions}
          multiple
          value={selected}
          onChange={onChange}
          onSearchSubmit={
            allowCustom
              ? (query) => {
                  const next = query.trim();
                  if (next && !value.includes(next)) onChange([...value, next]);
                }
              : undefined
          }
        >
          <Select.Trigger variant="select-lg" disabled={disabled}>
            <Select.Value<TAutomationOption>>
              {(items) =>
                items.length > 0 ? (
                  <span className="truncate">{items.map((option) => option.label).join(", ")}</span>
                ) : (
                  renderPlaceholder(placeholder)
                )
              }
            </Select.Value>
          </Select.Trigger>
        </Select>
      </div>
    );
  }

  const { value, onChange } = props;
  const selected = value ? (byId.get(value) ?? { id: value, label: value }) : null;
  return (
    <div className={cn("w-full min-w-0", className)}>
      <Select<TAutomationOption> {...common} value={selected} onChange={onChange}>
        <Select.Trigger variant="select-lg" disabled={disabled}>
          {selected ? (
            <>
              {selected.icon}
              <span className="grow truncate">{selected.label}</span>
            </>
          ) : (
            renderPlaceholder(placeholder)
          )}
        </Select.Trigger>
      </Select>
    </div>
  );
}
