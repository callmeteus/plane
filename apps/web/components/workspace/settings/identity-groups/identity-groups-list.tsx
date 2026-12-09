/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { DeleteOutline } from "@makeplane/propel/icons";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { EUserWorkspaceRoles, TWorkspaceIdentityGroup } from "@plane/types";
// components
import type { DataTableColumn } from "@/components/common/data-table";
import { DataTable } from "@/components/common/data-table";
// hooks
import { useWorkspaceIdentityGroup } from "@/hooks/store/use-workspace-identity-group";
// local imports
import { IdentityGroupRoleSelect } from "./role-select";

type Props = {
  workspaceSlug: string;
  groups: TWorkspaceIdentityGroup[];
  onRemove: (group: TWorkspaceIdentityGroup) => void;
};

export const IdentityGroupsList = observer(function IdentityGroupsList(props: Props) {
  const { workspaceSlug, groups, onRemove } = props;
  // hooks
  const { t } = useTranslation();
  const { updateGroup } = useWorkspaceIdentityGroup();

  const changeRole = async (group: TWorkspaceIdentityGroup, role: EUserWorkspaceRoles) => {
    if (role === group.role) return;
    try {
      await updateGroup(workspaceSlug, group.id, { role });
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.identity_groups.toasts.updated"),
      });
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    }
  };

  const columns: DataTableColumn<TWorkspaceIdentityGroup>[] = [
    {
      key: "group",
      content: t("workspace_settings.settings.identity_groups.columns.group"),
      tdRender: (group) => (
        <span className="block max-w-[360px] truncate text-body-xs-medium text-primary">{group.group_name}</span>
      ),
    },
    {
      key: "role",
      content: t("workspace_settings.settings.identity_groups.columns.role"),
      padding: "trigger",
      tdRender: (group) => (
        <div className="w-32">
          <IdentityGroupRoleSelect
            variant="select-ghost-md"
            value={group.role}
            onChange={(role) => void changeRole(group, role)}
          />
        </div>
      ),
    },
    {
      key: "actions",
      content: "",
      padding: "trigger",
      tdRender: (group) => (
        <div className="flex justify-end px-2">
          <IconButton
            variant="ghost"
            size="sm"
            aria-label={t("workspace_settings.settings.identity_groups.remove")}
            icon={<Icon icon={DeleteOutline} />}
            onClick={() => onRemove(group)}
          />
        </div>
      ),
    },
  ];

  return <DataTable<TWorkspaceIdentityGroup> columns={columns} data={groups} keyExtractor={(group) => group.id} />;
});
