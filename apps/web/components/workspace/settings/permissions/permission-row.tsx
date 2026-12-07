/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { Switch } from "@makeplane/propel/components/switch";
import { Select } from "@plane/blocks/select";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TTeam, TWorkspacePermissionKey, TWorkspacePermissionSetting } from "@plane/types";
// hooks
import { useWorkspacePermission } from "@/hooks/store/use-workspace-permission";

type Props = {
  workspaceSlug: string;
  setting: TWorkspacePermissionSetting;
  teams: TTeam[];
};

const PERMISSION_I18N: Record<TWorkspacePermissionKey, string> = {
  create_projects: "workspace_settings.settings.permissions.items.create_projects",
  view_analytics: "workspace_settings.settings.permissions.items.view_analytics",
  export_data: "workspace_settings.settings.permissions.items.export_data",
  invite_members: "workspace_settings.settings.permissions.items.invite_members",
};

/** One workspace permission: every member, or only the members of the chosen teams (admins always). */
export const WorkspacePermissionRow = observer(function WorkspacePermissionRow(props: Props) {
  const { workspaceSlug, setting, teams } = props;
  // hooks
  const { t } = useTranslation();
  const { updateSetting } = useWorkspacePermission();
  // derived values
  const i18nKey = PERMISSION_I18N[setting.key];
  const selectedTeams = teams.filter((team) => setting.team_ids.includes(team.id));

  const save = async (data: Partial<Omit<TWorkspacePermissionSetting, "key">>) => {
    try {
      await updateSetting(workspaceSlug, setting.key, data);
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.teams.toasts.error"),
      });
    }
  };

  return (
    <div className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="text-body-sm-medium text-primary">{t(`${i18nKey}.title`)}</span>
        <span className="text-body-xs-regular text-tertiary">{t(`${i18nKey}.description`)}</span>
      </div>
      <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end">
        <label className="flex cursor-pointer items-center gap-2 text-body-xs-medium text-secondary">
          <Switch
            size="sm"
            checked={setting.members_allowed}
            onCheckedChange={(checked) => void save({ members_allowed: checked })}
            aria-label={t("workspace_settings.settings.permissions.all_members")}
          />
          {t("workspace_settings.settings.permissions.all_members")}
        </label>
        {!setting.members_allowed && (
          <div className="w-60">
            <Select<TTeam>
              multiple
              getValues={() => teams}
              value={selectedTeams}
              onChange={(teamIds) => void save({ team_ids: teamIds })}
              getOptionValue={(team) => team.id}
              getOptionLabel={(team) => team.name}
              placeholder={t("workspace_settings.settings.permissions.choose_teams")}
              pinSelected={false}
            >
              <Select.Trigger<TTeam> variant="select-md">
                <span className="min-w-0 grow truncate text-left">
                  {selectedTeams.length > 0
                    ? selectedTeams.map((team) => team.name).join(", ")
                    : t("workspace_settings.settings.permissions.admins_only")}
                </span>
              </Select.Trigger>
            </Select>
          </div>
        )}
      </div>
    </div>
  );
});
