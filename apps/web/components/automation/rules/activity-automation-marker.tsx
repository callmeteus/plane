/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import type { TIssueActivity } from "@plane/types";

/** A change made by an automation rule: the rule's name and the event's URL (e.g. the pull request), when known.
 * Changes imported by a plugin carry `pluginName` (and the external item's URL) instead. */
export type TActivityAutomation = { ruleName: string | null; url: string | null; pluginName?: string | null };

// IssueActivity.comment of state changes made by the GitHub-only automations (PR #45); kept so their
// activity still reads "via automation"
const LEGACY_GITHUB_AUTOMATION_COMMENT = "GitHub automation updated the state to";

// "via automation <name>", "Automation: <name>", "automation rule <name>"
const AUTOMATION_COMMENT = /^(?:via\s+)?automation(?:\s+rule)?\s*[:\-–]?\s*["“']?(.+?)["”']?\s*$/i;

const safeUrl = (value: unknown): string | null =>
  typeof value === "string" && /^https?:\/\//i.test(value) ? value : null;

const asRecord = (value: unknown): Record<string, unknown> | null =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

/**
 * Reads the automation marker the backend puts on activities made by a rule:
 * an `attachments` entry `{ "automation": { "rule_id", "rule_name", "url" } }` (or those keys at the
 * entry's top level), or an `activity.comment` naming the automation with the URL in `attachments[0]`.
 */
export const getActivityAutomation = (activity: TIssueActivity | undefined): TActivityAutomation | null => {
  if (!activity) return null;
  const attachments: unknown[] = Array.isArray(activity.attachments) ? activity.attachments : [];
  for (const entry of attachments) {
    const record = asRecord(entry);
    if (!record) continue;
    const integration = asRecord(record.integration);
    if (integration && typeof integration.plugin_id === "string")
      return {
        ruleName: null,
        pluginName:
          typeof integration.plugin_name === "string" && integration.plugin_name
            ? integration.plugin_name
            : integration.plugin_id,
        url: safeUrl(integration.url),
      };
    const data = asRecord(record.automation) ?? record;
    if (typeof data.rule_name === "string" || typeof data.rule_id === "string")
      return {
        ruleName: typeof data.rule_name === "string" && data.rule_name ? data.rule_name : null,
        url: safeUrl(data.url) ?? safeUrl(data.event_url),
      };
  }
  const comment = activity.comment?.trim();
  if (!comment) return null;
  if (comment === LEGACY_GITHUB_AUTOMATION_COMMENT) return { ruleName: null, url: safeUrl(attachments[0]) };
  const match = AUTOMATION_COMMENT.exec(comment);
  if (match) return { ruleName: match[1] || null, url: safeUrl(attachments[0]) };
  return null;
};

/** " · via automation <rule>", linked to the event (e.g. the pull request) when there is one. */
export function ActivityAutomationMarker(props: { activity: TIssueActivity | undefined }) {
  const { t } = useTranslation();
  const automation = getActivityAutomation(props.activity);
  if (!automation) return null;
  const text = automation.pluginName
    ? t("plugins.activity_via", { name: automation.pluginName })
    : automation.ruleName
      ? t("automation_rules.activity.via_rule", { name: automation.ruleName })
      : t("automation_rules.activity.via_automation");
  return (
    <span className="text-tertiary">
      {" · "}
      {automation.url ? (
        <a href={automation.url} target="_blank" rel="noopener noreferrer" className="font-medium hover:underline">
          {text}
        </a>
      ) : (
        text
      )}
    </span>
  );
}
