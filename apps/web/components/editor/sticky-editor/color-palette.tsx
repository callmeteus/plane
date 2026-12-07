/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TSticky } from "@plane/types";

export const STICKY_COLORS_LIST: {
  key: string;
  /** Translation key of the colour name */
  i18n_label: string;
  backgroundColor: string;
}[] = [
  {
    key: "gray",
    i18n_label: "stickies.colors.gray",
    backgroundColor: "var(--editor-colors-gray-background)",
  },
  {
    key: "peach",
    i18n_label: "stickies.colors.peach",
    backgroundColor: "var(--editor-colors-peach-background)",
  },
  {
    key: "pink",
    i18n_label: "stickies.colors.pink",
    backgroundColor: "var(--editor-colors-pink-background)",
  },
  {
    key: "orange",
    i18n_label: "stickies.colors.orange",
    backgroundColor: "var(--editor-colors-orange-background)",
  },
  {
    key: "green",
    i18n_label: "stickies.colors.green",
    backgroundColor: "var(--editor-colors-green-background)",
  },
  {
    key: "light-blue",
    i18n_label: "stickies.colors.light_blue",
    backgroundColor: "var(--editor-colors-light-blue-background)",
  },
  {
    key: "dark-blue",
    i18n_label: "stickies.colors.dark_blue",
    backgroundColor: "var(--editor-colors-dark-blue-background)",
  },
  {
    key: "purple",
    i18n_label: "stickies.colors.purple",
    backgroundColor: "var(--editor-colors-purple-background)",
  },
];

type TProps = {
  handleUpdate: (data: Partial<TSticky>) => Promise<void>;
};

export function ColorPalette(props: TProps) {
  const { t } = useTranslation();
  const { handleUpdate } = props;
  return (
    <div className="space-y-1.5">
      <p className="text-caption-sm-semibold text-tertiary">{t("page_editor.toolbar.background_colors")}</p>
      <div role="group" aria-label={t("page_editor.toolbar.background_colors")} className="flex items-center gap-2">
        {STICKY_COLORS_LIST.map((color) => (
          <button
            key={color.key}
            type="button"
            aria-label={t(color.i18n_label)}
            onClick={() => {
              handleUpdate({
                background_color: color.key,
              });
            }}
            className="h-6 w-6 rounded-md transition-all hover:ring-2 hover:ring-accent-strong focus:ring-2 focus:ring-accent-strong focus:outline-none"
            style={{
              backgroundColor: color.backgroundColor,
            }}
          />
        ))}
      </div>
    </div>
  );
}
