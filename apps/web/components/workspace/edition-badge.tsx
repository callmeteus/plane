/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// ui
import { useTranslation } from "@plane/i18n";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// hooks
import { usePlatformOS } from "@/hooks/use-platform-os";
import packageJson from "package.json";

/** Self-hosted Community edition has no paid tiers, so the badge only names the edition and shows the version. */
export const WorkspaceEditionBadge = observer(function WorkspaceEditionBadge() {
  const { t } = useTranslation();
  const { isMobile } = usePlatformOS();

  return (
    <Tooltip
      label={t("workspace.edition_badge.version_tooltip", { version: packageJson.version })}
      disabled={isMobile}
    >
      <span className="cursor-default rounded-md px-2 py-1 text-body-xs-medium text-tertiary">Community</span>
    </Tooltip>
  );
});
