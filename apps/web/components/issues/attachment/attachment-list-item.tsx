/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";

import { useTranslation } from "@plane/i18n";
import { DeleteOutline, MoreHorizontalOutline, NewTabOutline } from "@makeplane/propel/icons";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import type { TIssueServiceType } from "@plane/types";
import { EIssueServiceType } from "@plane/types";
// ui
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@makeplane/propel/components/menu";
import { convertBytesToSize, getFileExtension, getFileName, getFileURL, renderFormattedDate } from "@plane/utils";
// components
//
import { getFileIcon } from "@/components/icons";
// helpers
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useMember } from "@/hooks/store/use-member";
import { usePlatformOS } from "@/hooks/use-platform-os";
// local imports
import { AttachmentImagePreview, isImageAttachment } from "./attachment-image-preview";

type TIssueAttachmentsListItem = {
  attachmentId: string;
  disabled?: boolean;
  issueServiceType?: TIssueServiceType;
};

export const IssueAttachmentsListItem = observer(function IssueAttachmentsListItem(props: TIssueAttachmentsListItem) {
  const { t } = useTranslation();
  // props
  const { attachmentId, disabled, issueServiceType = EIssueServiceType.ISSUES } = props;
  // store hooks
  const { getUserDetails } = useMember();
  const {
    attachment: { getAttachmentById },
    toggleDeleteAttachmentModal,
  } = useIssueDetail(issueServiceType);
  // derived values
  const attachment = attachmentId ? getAttachmentById(attachmentId) : undefined;
  const fileName = getFileName(attachment?.attributes.name ?? "");
  const fileExtension = getFileExtension(attachment?.attributes.name ?? "");
  const fileURL = getFileURL(attachment?.asset_url ?? "");
  // hooks
  const { isMobile } = usePlatformOS();
  // states
  const [isPreviewOpen, setIsPreviewOpen] = useState(false);
  const [hasImageError, setHasImageError] = useState(false);

  if (!attachment) return <></>;

  const fullName = `${fileName}.${fileExtension}`;
  const isImage = isImageAttachment(fileExtension);
  const uploader = attachment.created_by ? getUserDetails(attachment.created_by)?.display_name : undefined;

  return (
    <>
      {isImage && fileURL && (
        <AttachmentImagePreview
          isOpen={isPreviewOpen}
          onClose={() => setIsPreviewOpen(false)}
          src={fileURL}
          name={fullName}
        />
      )}
      <div className="group relative w-44 overflow-hidden rounded-md border border-subtle bg-layer-1 transition-colors hover:border-strong">
        <button
          type="button"
          className="block w-full text-left"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            // images open in the viewer, other files in a new tab
            if (isImage) setIsPreviewOpen(true);
            else window.open(fileURL, "_blank");
          }}
        >
          <div className="flex h-24 w-full items-center justify-center overflow-hidden bg-layer-2">
            {isImage && !hasImageError ? (
              <img
                src={fileURL}
                alt={fullName}
                loading="lazy"
                className="size-full object-cover"
                onError={() => setHasImageError(true)}
              />
            ) : (
              getFileIcon(fileExtension, 36)
            )}
          </div>
          <div className="flex flex-col gap-0.5 px-2.5 py-2">
            <Tooltip label={fullName} layout="stacked" disabled={isMobile}>
              <p className="truncate text-body-xs-medium text-secondary">{fullName}</p>
            </Tooltip>
            <Tooltip
              label={
                uploader
                  ? t("issue.attachment.uploaded_on", {
                      name: uploader,
                      date: renderFormattedDate(attachment.updated_at),
                    })
                  : renderFormattedDate(attachment.updated_at)
              }
              layout="stacked"
              disabled={isMobile}
            >
              <p className="truncate text-caption-sm-regular text-placeholder">
                {renderFormattedDate(attachment.updated_at)} · {convertBytesToSize(attachment.attributes.size)}
              </p>
            </Tooltip>
          </div>
        </button>

        {/* The card body opens the attachment, so the menu's own activation must not reach it. */}
        <div
          role="presentation"
          className="absolute top-1.5 right-1.5 rounded-sm bg-surface-1/90 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") e.stopPropagation();
          }}
        >
          <Menu>
            {/* Icon-only trigger, so it needs an explicit accessible name. */}
            <MenuTrigger
              render={
                <IconButton
                  variant="ghost"
                  size="sm"
                  disabled={disabled}
                  aria-label={t("aria_labels.common.more_actions")}
                  icon={<Icon icon={MoreHorizontalOutline} />}
                />
              }
            />
            <MenuContent side="bottom" align="end">
              <MenuItem
                icon={<Icon icon={NewTabOutline} />}
                label={t("open_in_new_tab")}
                onClick={() => window.open(fileURL, "_blank")}
              />
              <MenuItem
                icon={<Icon icon={DeleteOutline} />}
                label={t("common.actions.delete")}
                onClick={() => {
                  toggleDeleteAttachmentModal(attachmentId);
                }}
              />
            </MenuContent>
          </Menu>
        </div>
      </div>
    </>
  );
});
