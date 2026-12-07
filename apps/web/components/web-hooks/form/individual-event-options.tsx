/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { Control } from "react-hook-form";
import { Controller } from "react-hook-form";
import { CheckboxField } from "@makeplane/propel/components/checkbox-field";
import { useTranslation } from "@plane/i18n";
import type { IWebhook } from "@plane/types";

export const INDIVIDUAL_WEBHOOK_OPTIONS: {
  key: keyof IWebhook;
  /** Translation keys */
  i18n_label: string;
  i18n_description: string;
}[] = [
  {
    key: "project",
    i18n_label: "projects",
    i18n_description: "workspace_settings.settings.webhooks.events.project_description",
  },
  {
    key: "cycle",
    i18n_label: "cycles",
    i18n_description: "workspace_settings.settings.webhooks.events.cycle_description",
  },
  {
    key: "issue",
    i18n_label: "work_items",
    i18n_description: "workspace_settings.settings.webhooks.events.work_item_description",
  },
  {
    key: "module",
    i18n_label: "modules",
    i18n_description: "workspace_settings.settings.webhooks.events.module_description",
  },
  {
    key: "issue_comment",
    i18n_label: "workspace_settings.settings.webhooks.events.work_item_comments_label",
    i18n_description: "workspace_settings.settings.webhooks.events.work_item_comments_description",
  },
];

type Props = {
  control: Control<IWebhook, any>;
};

export function WebhookIndividualEventOptions({ control }: Props) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-1 gap-x-4 gap-y-8 px-6 lg:grid-cols-2">
      {INDIVIDUAL_WEBHOOK_OPTIONS.map((option) => (
        <Controller
          key={option.key}
          control={control}
          name={option.key}
          render={({ field: { onChange, value } }) => (
            <CheckboxField
              name={option.key}
              label={t(option.i18n_label)}
              size="lg"
              description={t(option.i18n_description)}
              stretch="full"
              checked={value === true}
              onCheckedChange={onChange}
            />
          )}
        />
      ))}
    </div>
  );
}
