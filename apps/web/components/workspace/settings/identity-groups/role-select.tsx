/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { ROLE } from "@plane/constants";
import { Select } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
import { EUserWorkspaceRoles } from "@plane/types";

type TRoleOption = { key: EUserWorkspaceRoles; label: string };

const ROLES: EUserWorkspaceRoles[] = [EUserWorkspaceRoles.ADMIN, EUserWorkspaceRoles.MEMBER, EUserWorkspaceRoles.GUEST];

type Props = {
  value: EUserWorkspaceRoles;
  onChange: (role: EUserWorkspaceRoles) => void;
  disabled?: boolean;
  variant?: "select-md" | "select-ghost-md";
};

/** Workspace role picker (Admin / Member / Guest) for an identity provider group. */
export function IdentityGroupRoleSelect(props: Props) {
  const { value, onChange, disabled = false, variant = "select-md" } = props;
  // hooks
  const { t } = useTranslation();
  // derived values
  const options: TRoleOption[] = ROLES.map((role) => ({ key: role, label: t(ROLE[role]) }));

  return (
    <Select<TRoleOption>
      value={options.find((option) => option.key === value) ?? null}
      onChange={(role) => onChange(Number(role) as EUserWorkspaceRoles)}
      getValues={() => options}
      getOptionValue={(option) => String(option.key)}
      getOptionLabel={(option) => option.label}
      showSearch={false}
      pinSelected={false}
      disabled={disabled}
    >
      <Select.Trigger<TRoleOption> variant={variant}>
        <span className="min-w-0 flex-1 truncate text-left">{t(ROLE[value])}</span>
      </Select.Trigger>
    </Select>
  );
}
