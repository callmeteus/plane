/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import Link from "next/link";
// plane imports
import {
  AddOutline,
  ChatOutline,
  CheckDoneOutline,
  GitMergeOutline,
  GitPullRequestOutline,
  InboxOutline,
  UserPlusOutline,
} from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// local imports
import type { TRuleTemplateKey } from "./helpers";
import { RULE_TEMPLATE_KEYS } from "./helpers";

const TEMPLATE_ICONS: Record<TRuleTemplateKey, ReactNode> = {
  pr_merged_done: <GitMergeOutline className="size-4" />,
  pr_opened_in_progress: <GitPullRequestOutline className="size-4" />,
  sub_items_done_parent_done: <CheckDoneOutline className="size-4" />,
  assign_creator: <UserPlusOutline className="size-4" />,
  due_tomorrow_notify: <InboxOutline className="size-4" />,
  comment_on_reopen: <ChatOutline className="size-4" />,
};

type Props = {
  /** Editor route of a new rule; the template goes in `?template=`. */
  newRuleHref: string;
};

/** Ready-made rules; picking one only pre-fills the editor. */
export function AutomationTemplatesGallery(props: Props) {
  const { newRuleHref } = props;
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-2">
      <span className="text-caption-md-medium text-secondary">{t("automation_rules.templates.title")}</span>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {RULE_TEMPLATE_KEYS.map((key) => (
          <Link
            key={key}
            href={`${newRuleHref}?template=${key}`}
            className="group flex items-start gap-3 rounded-lg border border-subtle bg-layer-1 p-3 transition-colors hover:border-strong hover:bg-layer-1-hover"
          >
            <span className="grid size-8 shrink-0 place-items-center rounded-md bg-layer-3 text-secondary">
              {TEMPLATE_ICONS[key]}
            </span>
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-body-xs-medium text-primary">{t(`automation_rules.templates.${key}.title`)}</span>
              <span className="text-caption-md-regular text-tertiary">
                {t(`automation_rules.templates.${key}.description`)}
              </span>
            </span>
            <AddOutline className="size-3.5 shrink-0 text-tertiary group-hover:text-primary" />
          </Link>
        ))}
      </div>
    </div>
  );
}
