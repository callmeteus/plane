/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { DeleteOutline, EditOutline, MoreHorizontalOutline } from "@makeplane/propel/icons";
// plane imports
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import { useTranslation } from "@plane/i18n";
import type { TTeam } from "@plane/types";
// components
import type { DataTableColumn } from "@/components/common/data-table";
import { DataTable } from "@/components/common/data-table";
import { ButtonAvatars } from "@/components/dropdowns/member/avatar";

type Props = {
  teams: TTeam[];
  /** Whether the current user may edit a team (workspace admin or one of its leads). */
  canEdit: (team: TTeam) => boolean;
  canDelete: boolean;
  onEdit: (team: TTeam) => void;
  onDelete: (team: TTeam) => void;
};

export const TeamsList = observer(function TeamsList(props: Props) {
  const { teams, canEdit, canDelete, onEdit, onDelete } = props;
  // plane hooks
  const { t } = useTranslation();

  const columns: DataTableColumn<TTeam>[] = [
    {
      key: "team",
      content: t("workspace_settings.settings.teams.columns.team"),
      tdRender: (team) => (
        <button
          type="button"
          disabled={!canEdit(team)}
          onClick={() => onEdit(team)}
          className="flex max-w-[360px] flex-col items-start gap-0.5 text-left enabled:cursor-pointer"
        >
          <span className="truncate text-body-xs-medium text-primary">{team.name}</span>
          {team.description && (
            <span className="line-clamp-1 text-caption-md-regular text-tertiary">{team.description}</span>
          )}
        </button>
      ),
    },
    {
      key: "members",
      content: t("workspace_settings.settings.teams.columns.members"),
      tdRender: (team) => (
        <div className="flex items-center gap-2">
          {team.member_ids.length > 0 && <ButtonAvatars showTooltip userIds={team.member_ids} max={4} />}
          <span className="text-body-xs-regular text-secondary">
            {t("workspace_settings.settings.teams.members_count", { count: team.member_ids.length })}
          </span>
        </div>
      ),
    },
    {
      key: "leads",
      content: t("workspace_settings.settings.teams.columns.leads"),
      tdRender: (team) =>
        team.lead_ids.length > 0 ? (
          <ButtonAvatars showTooltip userIds={team.lead_ids} max={3} />
        ) : (
          <span className="text-body-xs-regular text-placeholder">
            {t("workspace_settings.settings.teams.no_leads")}
          </span>
        ),
    },
    {
      key: "projects",
      content: t("workspace_settings.settings.teams.columns.projects"),
      tdRender: (team) => (
        <span className="text-body-xs-regular text-secondary">
          {t("workspace_settings.settings.teams.projects_count", { count: team.project_ids.length })}
        </span>
      ),
    },
    {
      key: "actions",
      content: "",
      padding: "trigger",
      tdRender: (team) =>
        canEdit(team) ? (
          <div className="flex justify-end px-2">
            <Menu>
              <MenuTrigger
                render={
                  <IconButton
                    variant="ghost"
                    size="sm"
                    aria-label={t("aria_labels.common.more_actions")}
                    icon={<Icon icon={MoreHorizontalOutline} />}
                  />
                }
              />
              <MenuContent side="bottom" align="end">
                <MenuItem
                  icon={<Icon icon={EditOutline} />}
                  label={t("common.actions.edit")}
                  onClick={() => onEdit(team)}
                />
                {canDelete && (
                  <>
                    <MenuSeparator />
                    <MenuItem
                      variant="danger"
                      icon={<Icon icon={DeleteOutline} />}
                      label={t("common.actions.delete")}
                      onClick={() => onDelete(team)}
                    />
                  </>
                )}
              </MenuContent>
            </Menu>
          </div>
        ) : null,
    },
  ];

  return <DataTable<TTeam> columns={columns} data={teams} keyExtractor={(team) => team.id} />;
});
