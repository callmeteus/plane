/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { EUserPermissions, EUserPermissionsLevel } from "@plane/constants";
import { EmptyStateCompact } from "@plane/blocks/empty-state";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TWorkspaceIdentityGroup } from "@plane/types";
// components
import { NotAuthorizedView } from "@/components/auth-screens/not-authorized-view";
import { PageHead } from "@/components/core/page-title";
import { SettingsContentWrapper } from "@/components/settings/content-wrapper";
import { SettingsHeading } from "@/components/settings/heading";
import {
  AddIdentityGroupForm,
  IdentityGroupsList,
  RemoveIdentityGroupModal,
} from "@/components/workspace/settings/identity-groups";
// hooks
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useWorkspaceIdentityGroup } from "@/hooks/store/use-workspace-identity-group";
import { useUserPermissions } from "@/hooks/store/user";
import { useIdentityProvider } from "@/hooks/use-identity-provider";
// local imports
import type { Route } from "./+types/page";
import { IdentityGroupsWorkspaceSettingsHeader } from "./header";

const WorkspaceIdentityGroupsSettingsPage = observer(function WorkspaceIdentityGroupsSettingsPage({
  params,
}: Route.ComponentProps) {
  const { workspaceSlug } = params;
  // states
  const [groupToRemove, setGroupToRemove] = useState<TWorkspaceIdentityGroup | undefined>(undefined);
  // store hooks
  const { t } = useTranslation();
  const { currentWorkspace } = useWorkspace();
  const { workspaceUserInfo, allowPermissions } = useUserPermissions();
  const { fetchGroups, getWorkspaceGroups } = useWorkspaceIdentityGroup();
  const { isEnabled: isProviderEnabled, name: provider } = useIdentityProvider();
  // derived values
  const isAdmin = allowPermissions([EUserPermissions.ADMIN], EUserPermissionsLevel.WORKSPACE);
  const groups = getWorkspaceGroups(workspaceSlug);
  const heading = isProviderEnabled
    ? t("workspace_settings.settings.identity_groups.heading", { provider })
    : t("workspace_settings.settings.identity_groups.title");
  const pageTitle = currentWorkspace?.name ? `${currentWorkspace.name} - ${heading}` : undefined;

  useSWR(
    isAdmin && isProviderEnabled ? `WORKSPACE_IDENTITY_GROUPS_${workspaceSlug}` : null,
    () => fetchGroups(workspaceSlug),
    { revalidateOnFocus: false }
  );

  if (workspaceUserInfo && !isAdmin) return <NotAuthorizedView section="settings" className="h-auto" />;

  return (
    <SettingsContentWrapper header={<IdentityGroupsWorkspaceSettingsHeader />}>
      <PageHead title={pageTitle} />
      <RemoveIdentityGroupModal
        workspaceSlug={workspaceSlug}
        group={groupToRemove}
        onClose={() => setGroupToRemove(undefined)}
      />
      <div className="w-full">
        <SettingsHeading
          title={heading}
          description={
            isProviderEnabled ? t("workspace_settings.settings.identity_groups.description", { provider }) : undefined
          }
        />
        {!isProviderEnabled ? (
          <p className="mt-4 rounded-lg border border-subtle bg-surface-1 px-4 py-3 text-body-xs-regular text-secondary">
            {t("workspace_settings.settings.identity_groups.oidc_disabled")}
          </p>
        ) : (
          <div className="mt-4 flex flex-col gap-4">
            <AddIdentityGroupForm workspaceSlug={workspaceSlug} />
            {!groups ? (
              <Loader className="space-y-2">
                <Loader.Item height="48px" />
                <Loader.Item height="48px" />
              </Loader>
            ) : groups.length > 0 ? (
              <IdentityGroupsList
                workspaceSlug={workspaceSlug}
                groups={groups}
                onRemove={(group) => setGroupToRemove(group)}
              />
            ) : (
              <EmptyStateCompact
                assetKey="members"
                title={t("workspace_settings.settings.identity_groups.empty.title")}
                description={t("workspace_settings.settings.identity_groups.empty.description", { provider })}
                align="center"
                rootClassName="rounded-lg border border-subtle bg-surface-1 py-10"
              />
            )}
            <p className="text-body-xs-regular text-tertiary">
              {t("workspace_settings.settings.identity_groups.sync_note", { provider })}
            </p>
          </div>
        )}
      </div>
    </SettingsContentWrapper>
  );
});

export default WorkspaceIdentityGroupsSettingsPage;
