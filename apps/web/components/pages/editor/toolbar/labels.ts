/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// The editor package has no i18n dependency, so the toolbar item names and color names it exports
// are mapped to translation keys here, at the render site.

type TTranslate = (key: string, params?: Record<string, unknown>) => string;

const TOOLBAR_ITEM_LABEL_KEYS: Record<string, string> = {
  text: "page_editor.toolbar.text_fallback",
  "text-align-left": "page_editor.toolbar.align_left",
  "text-align-center": "page_editor.toolbar.align_center",
  "text-align-right": "page_editor.toolbar.align_right",
  bold: "page_editor.toolbar.bold",
  italic: "page_editor.toolbar.italic",
  underline: "page_editor.toolbar.underline",
  strikethrough: "page_editor.toolbar.strikethrough",
  "bulleted-list": "page_editor.toolbar.bulleted_list",
  "numbered-list": "page_editor.toolbar.numbered_list",
  "to-do-list": "page_editor.toolbar.to_do_list",
  quote: "page_editor.toolbar.quote",
  code: "page_editor.toolbar.code",
  table: "page_editor.toolbar.table",
  image: "page_editor.toolbar.image",
};

const COLOR_LABEL_KEYS: Record<string, string> = {
  gray: "stickies.colors.gray",
  peach: "stickies.colors.peach",
  pink: "stickies.colors.pink",
  orange: "stickies.colors.orange",
  green: "stickies.colors.green",
  "light-blue": "stickies.colors.light_blue",
  "dark-blue": "stickies.colors.dark_blue",
  purple: "stickies.colors.purple",
};

/** Label for a toolbar item by its render key; headings are "Heading {level}". */
export const getToolbarItemLabel = (renderKey: string, fallback: string, translate: TTranslate): string => {
  const headingMatch = /^h([1-6])$/.exec(renderKey);
  if (headingMatch) return translate("page_editor.toolbar.heading", { level: Number(headingMatch[1]) });
  const key = TOOLBAR_ITEM_LABEL_KEYS[renderKey];
  return key ? translate(key) : fallback;
};

/** Label for a color by its key in COLORS_LIST. */
export const getToolbarColorLabel = (colorKey: string, fallback: string, translate: TTranslate): string => {
  const key = COLOR_LABEL_KEYS[colorKey];
  return key ? translate(key) : fallback;
};
