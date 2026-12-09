/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { TextArea } from "@makeplane/propel/components/text-area";
import { BracesOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// local imports
import { useAutomationEditor } from "./editor-context";

type Props = {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  /** Text area (comments, messages) or a single line (titles). */
  multiline?: boolean;
};

/** A template with smart values: free text where "{{work_item.key}}"-style placeholders are replaced on run. */
export function AutomationTemplateInput(props: Props) {
  const { value, onChange, placeholder, multiline = true } = props;
  const { t } = useTranslation();
  const { disabled, smartValues } = useAutomationEditor();
  // the text area's control ref is typed for inputs, so the element is found through its wrapper
  const wrapperRef = useRef<HTMLDivElement>(null);

  /** Inserts the smart value at the caret (or at the end when the field was never focused). */
  const insert = (smartValue: string) => {
    const token = `{{${smartValue}}}`;
    const element = wrapperRef.current?.querySelector<HTMLTextAreaElement | HTMLInputElement>("textarea, input");
    const start = element?.selectionStart ?? value.length;
    const end = element?.selectionEnd ?? value.length;
    const next = `${value.slice(0, start)}${token}${value.slice(end)}`;
    onChange(next);
    requestAnimationFrame(() => {
      if (!element) return;
      element.focus();
      const caret = start + token.length;
      element.setSelectionRange(caret, caret);
    });
  };

  return (
    <div className="flex flex-col gap-1.5">
      <div ref={wrapperRef}>
        {multiline ? (
          <TextArea
            size="lg"
            surface="field"
            autoResize
            maxRows={10}
            value={value}
            disabled={disabled}
            placeholder={placeholder}
            onChange={(event) => onChange(event.target.value)}
          />
        ) : (
          <Input
            size="lg"
            value={value}
            disabled={disabled}
            placeholder={placeholder}
            onChange={(event) => onChange(event.target.value)}
          />
        )}
      </div>
      {smartValues.length > 0 && !disabled && (
        <div className="flex">
          <Menu>
            <MenuTrigger
              render={
                <Button
                  variant="ghost"
                  size="sm"
                  stretch="auto"
                  icon={<BracesOutline className="size-3.5" />}
                  label={t("automation_rules.editor.insert_smart_value")}
                />
              }
            />
            <MenuContent side="bottom" align="start">
              {smartValues.map((smartValue) => (
                <MenuItem key={smartValue} label={`{{${smartValue}}}`} onClick={() => insert(smartValue)} />
              ))}
            </MenuContent>
          </Menu>
        </div>
      )}
    </div>
  );
}
