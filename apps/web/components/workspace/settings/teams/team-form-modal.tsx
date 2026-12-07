/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { InputField } from "@makeplane/propel/components/input-field";
import { TextAreaField } from "@makeplane/propel/components/text-area-field";
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TTeam, TTeamFormData } from "@plane/types";
// components
import { MemberSelect } from "@/components/dropdowns/member/member-select";
// hooks
import { useTeam } from "@/hooks/store/use-team";

type Props = {
  workspaceSlug: string;
  isOpen: boolean;
  onClose: () => void;
  /** The team to edit; omit to create one. */
  team?: TTeam;
};

const defaultValues: TTeamFormData = { name: "", description: "", member_ids: [], lead_ids: [] };

export const TeamFormModal = observer(function TeamFormModal(props: Props) {
  const { workspaceSlug, isOpen, onClose, team } = props;
  // hooks
  const { t } = useTranslation();
  const { createTeam, saveTeam } = useTeam();
  const {
    control,
    handleSubmit,
    reset,
    setValue,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<TTeamFormData>({ defaultValues });
  // derived values
  const memberIds = watch("member_ids");
  const isEditing = !!team;

  useEffect(() => {
    if (!isOpen) return;
    reset(
      team
        ? {
            name: team.name,
            description: team.description,
            member_ids: team.member_ids,
            lead_ids: team.lead_ids,
          }
        : defaultValues
    );
  }, [isOpen, team, reset]);

  const handleMembersChange = (ids: string[], onChange: (ids: string[]) => void) => {
    onChange(ids);
    // a lead has to be a member: drop leads that were removed from the members
    setValue(
      "lead_ids",
      watch("lead_ids").filter((leadId) => ids.includes(leadId))
    );
  };

  const onSubmit = async (data: TTeamFormData) => {
    const payload = { ...data, name: data.name.trim(), description: data.description.trim() };
    try {
      if (team) await saveTeam(workspaceSlug, team.id, payload);
      else await createTeam(workspaceSlug, payload);
      setToast({
        type: "success",
        title: t("workspace_settings.settings.teams.toasts.success_title"),
        message: t(
          isEditing
            ? "workspace_settings.settings.teams.toasts.updated"
            : "workspace_settings.settings.teams.toasts.created"
        ),
      });
      onClose();
    } catch (error) {
      const nameError = (error as { name?: string[] } | undefined)?.name?.[0];
      setToast({
        type: "error",
        title: t("workspace_settings.settings.teams.toasts.error_title"),
        message: nameError ?? t("workspace_settings.settings.teams.toasts.error"),
      });
    }
  };

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <form onSubmit={handleSubmit(onSubmit)} className="flex min-h-0 flex-1 flex-col">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>
                  {t(
                    isEditing
                      ? "workspace_settings.settings.teams.edit_team"
                      : "workspace_settings.settings.teams.create_team"
                  )}
                </DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody tabIndex={0}>
              <div className="flex flex-col gap-5">
                <Controller
                  control={control}
                  name="name"
                  rules={{
                    validate: (value) =>
                      value.trim().length > 0 || t("workspace_settings.settings.teams.form.name_required"),
                  }}
                  render={({ field: { value, onChange, ref } }) => (
                    <InputField
                      size="lg"
                      orientation="vertical"
                      id="team-name"
                      name="name"
                      label={t("workspace_settings.settings.teams.form.name")}
                      required
                      error={errors.name?.message}
                      value={value}
                      onChange={onChange}
                      ref={ref}
                      placeholder={t("workspace_settings.settings.teams.form.name_placeholder")}
                    />
                  )}
                />
                <Controller
                  control={control}
                  name="description"
                  render={({ field: { value, onChange } }) => (
                    <div className="flex flex-col gap-1.5">
                      <label htmlFor="team-description" className="text-body-xs-medium text-secondary">
                        {t("workspace_settings.settings.teams.form.description")}
                      </label>
                      <TextAreaField
                        size="lg"
                        autoResize
                        maxRows={6}
                        id="team-description"
                        name="description"
                        value={value}
                        onChange={onChange}
                        placeholder={t("workspace_settings.settings.teams.form.description_placeholder")}
                      />
                    </div>
                  )}
                />
                <Controller
                  control={control}
                  name="member_ids"
                  render={({ field: { value, onChange } }) => (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-body-xs-medium text-secondary">
                        {t("workspace_settings.settings.teams.form.members")}
                      </span>
                      <MemberSelect
                        multiple
                        value={value}
                        onChange={(ids) => handleMembersChange(ids, onChange)}
                        variant="select-md"
                        placeholder={t("workspace_settings.settings.teams.form.members_placeholder")}
                        multipleLabel={(count) => t("workspace_settings.settings.teams.members_count", { count })}
                      />
                    </div>
                  )}
                />
                <Controller
                  control={control}
                  name="lead_ids"
                  render={({ field: { value, onChange } }) => (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-body-xs-medium text-secondary">
                        {t("workspace_settings.settings.teams.form.leads")}
                      </span>
                      <MemberSelect
                        multiple
                        value={value}
                        onChange={onChange}
                        memberIds={memberIds}
                        disabled={memberIds.length === 0}
                        variant="select-md"
                        placeholder={t("workspace_settings.settings.teams.form.leads_placeholder")}
                        multipleLabel={(count) => t("workspace_settings.settings.teams.leads_count", { count })}
                      />
                      <span className="text-caption-md-regular text-tertiary">
                        {t("workspace_settings.settings.teams.form.leads_hint")}
                      </span>
                    </div>
                  )}
                />
              </div>
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button variant="secondary" size="md" stretch="auto" onClick={onClose} label={t("cancel")} />
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              type="submit"
              loading={isSubmitting}
              label={t(
                isEditing ? "workspace_settings.settings.teams.save" : "workspace_settings.settings.teams.create_team"
              )}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
