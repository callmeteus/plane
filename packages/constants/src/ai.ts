/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export enum AI_EDITOR_TASKS {
  ASK_ANYTHING = "ASK_ANYTHING",
}

export const LOADING_TEXTS_I18N_KEYS = {
  [AI_EDITOR_TASKS.ASK_ANYTHING]: "page_editor.ai.pi_is_generating_response",
} satisfies { [key in AI_EDITOR_TASKS]: string };
