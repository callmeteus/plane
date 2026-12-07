/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import { Dialog, DialogContent, DialogTitle } from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { CloseOutline, NewTabOutline } from "@makeplane/propel/icons";

const IMAGE_EXTENSIONS = new Set(["png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "avif"]);

/** Whether an attachment can be shown inline as an image, judging by its file extension. */
export const isImageAttachment = (extension: string) => IMAGE_EXTENSIONS.has(extension.toLowerCase());

type Props = {
  isOpen: boolean;
  onClose: () => void;
  src: string;
  name: string;
};

/** Full-size view of an image attachment, with a shortcut to open the original file. */
export function AttachmentImagePreview(props: Props) {
  const { isOpen, onClose, src, name } = props;
  const { t } = useTranslation();

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="xl" aria-label={name}>
        <div className="flex items-center justify-between gap-3 border-b border-subtle px-4 py-2">
          <div className="min-w-0 truncate">
            <DialogTitle>{name}</DialogTitle>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <IconButton
              variant="ghost"
              size="sm"
              aria-label={t("open_in_new_tab")}
              icon={<Icon icon={NewTabOutline} />}
              onClick={() => window.open(src, "_blank", "noopener,noreferrer")}
            />
            <IconButton
              variant="ghost"
              size="sm"
              aria-label={t("close")}
              icon={<Icon icon={CloseOutline} />}
              onClick={onClose}
            />
          </div>
        </div>
        <div className="flex items-center justify-center bg-layer-1 p-4">
          <img src={src} alt={name} className="max-h-[75vh] max-w-full object-contain" />
        </div>
      </DialogContent>
    </Dialog>
  );
}
