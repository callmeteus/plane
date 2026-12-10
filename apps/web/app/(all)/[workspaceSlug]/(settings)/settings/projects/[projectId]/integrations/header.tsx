/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { PROJECT_SETTINGS } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { Breadcrumbs } from "@plane/blocks/breadcrumb";
// components
import { BreadcrumbLink } from "@/components/common/breadcrumb-link";
import { SettingsPageHeader } from "@/components/settings/page-header";
import { PROJECT_SETTINGS_ICONS } from "@/components/settings/project/sidebar/item-icon";

/** Breadcrumb of the project integrations pages; `pluginName` adds the plugin's crumb. */
export const IntegrationsProjectSettingsHeader = observer(function IntegrationsProjectSettingsHeader(props: {
  workspaceSlug: string;
  projectId: string;
  pluginName?: string;
}) {
  const { workspaceSlug, projectId, pluginName } = props;
  const { t } = useTranslation();
  const settingsDetails = PROJECT_SETTINGS.integrations;
  const Icon = PROJECT_SETTINGS_ICONS.integrations;

  return (
    <SettingsPageHeader
      leftItem={
        <div className="flex items-center gap-2">
          <Breadcrumbs>
            <Breadcrumbs.Item
              component={
                <BreadcrumbLink
                  label={t(settingsDetails.i18n_label)}
                  href={pluginName ? `/${workspaceSlug}/settings/projects/${projectId}/integrations/` : undefined}
                  icon={<Icon className="size-4 text-tertiary" />}
                />
              }
            />
            {pluginName && <Breadcrumbs.Item component={<BreadcrumbLink label={pluginName} isLast />} />}
          </Breadcrumbs>
        </div>
      }
    />
  );
});
