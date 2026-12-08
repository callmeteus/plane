/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { Select } from "@plane/blocks/select";
import { ROLE } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { EUserProjectRoles } from "@plane/types";

type TRoleOption = { key: string; label: string };

// highest role first
const ROLE_OPTIONS: TRoleOption[] = [EUserProjectRoles.ADMIN, EUserProjectRoles.MEMBER, EUserProjectRoles.GUEST].map(
  (role) => ({ key: String(role), label: ROLE[role] })
);

type Props = {
  value: EUserProjectRoles;
  onChange: (role: EUserProjectRoles) => void;
  disabled?: boolean;
};

/** Admin / Member / Guest picker for the role a team gets on a project. */
export function TeamRoleSelect(props: Props) {
  const { value, onChange, disabled } = props;
  const { t } = useTranslation();
  const selected = ROLE_OPTIONS.find((option) => option.key === String(value)) ?? null;

  return (
    <Select<TRoleOption>
      getValues={() => ROLE_OPTIONS}
      value={selected}
      onChange={(key) => {
        if (key) onChange(Number(key) as EUserProjectRoles);
      }}
      getOptionValue={(option) => option.key}
      getOptionLabel={(option) => t(option.label)}
      placeholder={t("role")}
      showSearch={false}
      pinSelected={false}
      disabled={disabled}
    >
      <Select.Trigger<TRoleOption> variant="select-ghost-md">
        <span className="min-w-0 grow truncate text-left">{selected ? t(selected.label) : t("role")}</span>
      </Select.Trigger>
    </Select>
  );
}
