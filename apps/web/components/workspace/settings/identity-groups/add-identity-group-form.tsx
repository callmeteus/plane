/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { FormEvent } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Input } from "@makeplane/propel/components/input";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import { EUserWorkspaceRoles } from "@plane/types";
// hooks
import { useWorkspaceIdentityGroup } from "@/hooks/store/use-workspace-identity-group";
// local imports
import { IdentityGroupRoleSelect } from "./role-select";

type Props = {
  workspaceSlug: string;
};

/** Links an identity provider group to the workspace: its exact name and the role its people get. */
export const AddIdentityGroupForm = observer(function AddIdentityGroupForm(props: Props) {
  const { workspaceSlug } = props;
  // states
  const [groupName, setGroupName] = useState("");
  const [role, setRole] = useState<EUserWorkspaceRoles>(EUserWorkspaceRoles.MEMBER);
  const [isSubmitting, setIsSubmitting] = useState(false);
  // hooks
  const { t } = useTranslation();
  const { createGroup } = useWorkspaceIdentityGroup();
  // derived values
  const trimmedName = groupName.trim();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!trimmedName || isSubmitting) return;
    setIsSubmitting(true);
    try {
      await createGroup(workspaceSlug, { group_name: trimmedName, role });
      setGroupName("");
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t("workspace_settings.settings.identity_groups.toasts.added"),
      });
    } catch {
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: t("workspace_settings.settings.identity_groups.toasts.add_error"),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={(event) => void handleSubmit(event)}
      className="flex flex-col gap-2 sm:flex-row sm:items-center"
      aria-label={t("workspace_settings.settings.identity_groups.form.add")}
    >
      <div className="min-w-0 grow">
        <Input
          size="md"
          value={groupName}
          onChange={(event) => setGroupName(event.target.value)}
          placeholder={t("workspace_settings.settings.identity_groups.form.group_name_placeholder")}
          aria-label={t("workspace_settings.settings.identity_groups.form.group_name")}
          maxLength={255}
        />
      </div>
      <div className="w-full sm:w-36">
        <IdentityGroupRoleSelect value={role} onChange={setRole} />
      </div>
      <Button
        variant="primary"
        size="md"
        stretch="auto"
        type="submit"
        loading={isSubmitting}
        disabled={!trimmedName}
        label={t("workspace_settings.settings.identity_groups.form.add")}
      />
    </form>
  );
});
