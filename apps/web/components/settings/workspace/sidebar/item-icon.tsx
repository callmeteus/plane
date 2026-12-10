/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IconGlyph } from "@makeplane/propel/components/icon";
import {
  AutomationsOutline,
  BuildingOutline,
  ExportOutline,
  Github,
  GroupSyncOutline,
  IntegrationsOutline,
  MembersOutline,
  ShieldOutline,
  TeamspacesOutline,
  WebhooksOutline,
} from "@makeplane/propel/icons";
// plane imports
import type { ISvgIcons } from "@plane/blocks/icons";
import type { TWorkspaceSettingsTabs } from "@plane/types";

export const WORKSPACE_SETTINGS_ICONS: Record<TWorkspaceSettingsTabs, IconGlyph | React.FC<ISvgIcons>> = {
  general: BuildingOutline,
  members: MembersOutline,
  teams: TeamspacesOutline,
  permissions: ShieldOutline,
  identity_groups: GroupSyncOutline,
  automations: AutomationsOutline,
  integrations: IntegrationsOutline,
  github: Github,
  export: ExportOutline,
  webhooks: WebhooksOutline,
};
