/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Badge } from "@makeplane/propel/components/badge";
import type { BadgeProps } from "@makeplane/propel/components/badge";
import { useTranslation } from "@plane/i18n";
import type { TAutomationActionStatus, TAutomationRunStatus } from "@plane/types";

type TBadgeVariant = NonNullable<BadgeProps["variant"]>;

const STATUS_VARIANTS: Record<TAutomationRunStatus, TBadgeVariant> = {
  success: "success",
  no_match: "neutral",
  skipped: "grey",
  error: "danger",
  partial: "warning",
};

export const AUTOMATION_RUN_STATUSES: TAutomationRunStatus[] = ["success", "partial", "error", "skipped", "no_match"];

/** Status of a run (or of one action inside it). */
export function AutomationRunStatusBadge(props: { status: TAutomationRunStatus | TAutomationActionStatus }) {
  const { status } = props;
  const { t } = useTranslation();
  return (
    <Badge
      variant={STATUS_VARIANTS[status] ?? "neutral"}
      size="xs"
      label={t(`automation_rules.run_status.${status}`)}
    />
  );
}
