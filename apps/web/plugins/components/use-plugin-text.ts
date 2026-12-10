/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback } from "react";
import { useTranslation } from "@plane/i18n";
import type { TPluginManifest, TPluginSettingField } from "@plane/types";

/**
 * Texts of a plugin in the user's language, with the English text from the API as the fallback:
 *
 * - `plugin_catalog.<pluginId>.name` / `.description`
 * - `plugin_catalog.<pluginId>.fields.<key>.label` / `.hint` / `.options.<value>`
 * - framework link fields (status_map, epic_mode, ...): `plugins.link_fields.<key>.label` / `.hint` / `.options.<value>`
 */
export const usePluginText = (pluginId: string) => {
  const { t } = useTranslation();

  const translate = useCallback(
    (keys: string[], fallback: string) => {
      for (const key of keys) {
        const value = t(key);
        if (value && value !== key) return value;
      }
      return fallback;
    },
    [t]
  );

  const name = useCallback(
    (plugin: Pick<TPluginManifest, "name">) => translate([`plugin_catalog.${pluginId}.name`], plugin.name),
    [pluginId, translate]
  );
  const description = useCallback(
    (plugin: Pick<TPluginManifest, "description">) =>
      translate([`plugin_catalog.${pluginId}.description`], plugin.description),
    [pluginId, translate]
  );
  const fieldLabel = useCallback(
    (field: TPluginSettingField) =>
      translate(
        [`plugin_catalog.${pluginId}.fields.${field.key}.label`, `plugins.link_fields.${field.key}.label`],
        field.label
      ),
    [pluginId, translate]
  );
  const fieldHint = useCallback(
    (field: TPluginSettingField) =>
      field.hint
        ? translate(
            [`plugin_catalog.${pluginId}.fields.${field.key}.hint`, `plugins.link_fields.${field.key}.hint`],
            field.hint
          )
        : "",
    [pluginId, translate]
  );
  const optionLabel = useCallback(
    (field: TPluginSettingField, value: string, fallback: string) =>
      translate(
        [
          `plugin_catalog.${pluginId}.fields.${field.key}.options.${value}`,
          `plugins.link_fields.${field.key}.options.${value}`,
        ],
        fallback
      ),
    [pluginId, translate]
  );

  return { t, name, description, fieldLabel, fieldHint, optionLabel };
};
