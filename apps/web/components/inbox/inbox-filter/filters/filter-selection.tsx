/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// hooks
import { useLabel } from "@/hooks/store/use-label";
import { useMember } from "@/hooks/store/use-member";
// local imports
import { FilterDate } from "./date";
import { FilterLabels } from "./labels";
import { FilterMember } from "./members";
import { FilterPriority } from "./priority";
import { FilterStatus } from "./status";
import { useTranslation } from "@plane/i18n";

export const InboxIssueFilterSelection = observer(function InboxIssueFilterSelection() {
  // translation
  const { t } = useTranslation();
  // hooks
  const {
    project: { projectMemberIds },
  } = useMember();
  const { projectLabels } = useLabel();

  return (
    <>
      {/* status */}
      <FilterStatus />
      {/* Priority */}
      <FilterPriority />
      {/* assignees */}
      <FilterMember filterKey="assignees" label={t("common.assignees")} memberIds={projectMemberIds ?? []} />
      {/* Created By */}
      <FilterMember
        filterKey="created_by"
        label={t("inbox_issue.filters.created_by")}
        memberIds={projectMemberIds ?? []}
      />
      {/* Labels */}
      <FilterLabels labels={projectLabels ?? []} />
      {/* Created at */}
      <FilterDate filterKey="created_at" label={t("project_modules.order_by.created_at")} />
      {/* Updated at */}
      <FilterDate filterKey="updated_at" label={t("inbox_issue.filters.last_updated_date")} />
    </>
  );
});
