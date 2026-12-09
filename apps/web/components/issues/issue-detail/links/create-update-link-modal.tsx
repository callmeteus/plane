/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useState } from "react";
import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "@plane/i18n";
// plane types
import { Button } from "@makeplane/propel/components/button";
import type { TIssueLinkEditableFields, TIssueServiceType } from "@plane/types";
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
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useGoogleDrivePicker } from "@/hooks/use-google-drive-picker";
// local imports
import { GoogleDriveLogo } from "../../issue-detail-widgets/google-drive/google-drive-logo";
// types
import type { TLinkOperations } from "./root";

export type TLinkOperationsModal = Exclude<TLinkOperations, "remove">;

export type TIssueLinkCreateFormFieldOptions = TIssueLinkEditableFields & {
  id?: string;
};

export type TIssueLinkCreateEditModal = {
  isModalOpen: boolean;
  handleOnClose?: () => void;
  linkOperations: TLinkOperationsModal;
  issueServiceType: TIssueServiceType;
};

const defaultValues: TIssueLinkCreateFormFieldOptions = {
  title: "",
  url: "",
};

export const IssueLinkCreateUpdateModal = observer(function IssueLinkCreateUpdateModal(
  props: TIssueLinkCreateEditModal
) {
  const { isModalOpen, handleOnClose, linkOperations, issueServiceType } = props;
  // i18n
  const { t } = useTranslation();
  // react hook form
  const {
    formState: { errors, isSubmitting },
    handleSubmit,
    control,
    reset,
    setValue,
  } = useForm<TIssueLinkCreateFormFieldOptions>({
    defaultValues,
  });
  // store hooks
  const { issueLinkData: preloadedData, setIssueLinkData } = useIssueDetail(issueServiceType);

  // Google Drive (shown only when the instance admin turned it on)
  const { isEnabled: isDriveEnabled, isPickerOpen, pickFiles: pickDriveFiles } = useGoogleDrivePicker();
  const [isAddingDriveLinks, setIsAddingDriveLinks] = useState(false);

  const onClose = () => {
    setIssueLinkData(null);
    if (handleOnClose) handleOnClose();
  };

  const handleDrivePick = async () => {
    const files = await pickDriveFiles();
    const [first] = files;
    if (!first) return;
    // one file fills the form, so the title can still be edited before adding it
    if (files.length === 1 || preloadedData?.id) {
      setValue("url", first.url, { shouldDirty: true, shouldValidate: true });
      setValue("title", first.name, { shouldDirty: true });
      return;
    }
    // several files become one link each
    setIsAddingDriveLinks(true);
    try {
      for (const file of files) {
        // oxlint-disable-next-line no-await-in-loop -- links are created in the order they were picked
        await linkOperations.create({ title: file.name, url: file.url });
      }
      onClose();
    } catch (error) {
      console.error("Failed to add Google Drive links", error);
    } finally {
      setIsAddingDriveLinks(false);
    }
  };

  const handleFormSubmit = async (formData: TIssueLinkCreateFormFieldOptions) => {
    const parsedUrl = formData.url.startsWith("http") ? formData.url : `http://${formData.url}`;
    try {
      if (!formData || !formData.id) await linkOperations.create({ title: formData.title, url: parsedUrl });
      else await linkOperations.update(formData.id, { title: formData.title, url: parsedUrl });
      onClose();
    } catch (error) {
      console.error("error", error);
    }
  };

  useEffect(() => {
    if (isModalOpen) reset({ ...defaultValues, ...preloadedData });
  }, [preloadedData, reset, isModalOpen]);

  return (
    <Dialog
      // hidden while the Google Drive picker is open, so the dialog's focus trap does not block the picker; the form
      // keeps its values and the dialog comes back with the picked file
      open={isModalOpen && !isPickerOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md">
        <form onSubmit={handleSubmit(handleFormSubmit)} className="flex min-h-0 flex-1 flex-col">
          <DialogMain>
            <DialogHeader>
              <DialogHeading>
                <DialogTitle>{preloadedData?.id ? t("common.update_link") : t("common.add_link")}</DialogTitle>
              </DialogHeading>
            </DialogHeader>
            <DialogBody render={<div className="space-y-3" />}>
              {isDriveEnabled && (
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  loading={isAddingDriveLinks}
                  icon={<GoogleDriveLogo className="size-4" />}
                  onClick={() => void handleDrivePick()}
                  label={t("issue.links.attach_from_drive")}
                />
              )}
              <Controller
                control={control}
                name="url"
                rules={{
                  required: t("issue.links.url_required"),
                }}
                render={({ field: { value, onChange, ref } }) => (
                  <InputField
                    size="lg"
                    orientation="vertical"
                    id="url"
                    type="text"
                    label={t("common.url")}
                    value={value}
                    onChange={onChange}
                    ref={ref}
                    error={errors.url ? t("common.url_is_invalid") : undefined}
                    placeholder={t("common.type_or_paste_a_url")}
                  />
                )}
              />
              <Controller
                control={control}
                name="title"
                render={({ field: { value, onChange, ref } }) => (
                  <InputField
                    size="lg"
                    orientation="vertical"
                    id="title"
                    type="text"
                    label={t("common.display_title")}
                    hint={t("common.optional")}
                    value={value}
                    onChange={onChange}
                    ref={ref}
                    error={errors.title?.message}
                    placeholder={t("common.link_title_placeholder")}
                  />
                )}
              />
            </DialogBody>
          </DialogMain>
          <DialogActions>
            <Button variant="secondary" size="md" stretch="auto" onClick={onClose} label={t("common.cancel")} />
            <Button
              variant="primary"
              size="md"
              stretch="auto"
              type="submit"
              loading={isSubmitting}
              label={`${
                preloadedData?.id
                  ? isSubmitting
                    ? t("common.updating")
                    : t("common.update")
                  : isSubmitting
                    ? t("common.adding")
                    : t("common.add")
              } ${t("common.link")}`}
            />
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
});
