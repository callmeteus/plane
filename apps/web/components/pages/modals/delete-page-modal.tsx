/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// ui
import { useParams } from "next/navigation";
import { setToast } from "@plane/blocks/toast";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { getPageName } from "@plane/utils";
// constants
// plane web hooks
import { useAppRouter } from "@/hooks/use-app-router";
import type { EPageStoreType } from "@/hooks/store";
import { usePageStore } from "@/hooks/store";
// store
import type { TPageInstance } from "@/store/pages/base-page";
import { useTranslation } from "@plane/i18n";

type TConfirmPageDeletionProps = {
  isOpen: boolean;
  onClose: () => void;
  page: TPageInstance;
  storeType: EPageStoreType;
};

export const DeletePageModal = observer(function DeletePageModal(props: TConfirmPageDeletionProps) {
  const { isOpen, onClose, page, storeType } = props;
  // translation
  const { t } = useTranslation();
  // states
  const [isDeleting, setIsDeleting] = useState(false);
  // store hooks
  const { removePage } = usePageStore(storeType);

  // derived values
  const { id: pageId, name } = page;

  const handleClose = () => {
    setIsDeleting(false);
    onClose();
  };

  const router = useAppRouter();
  const { pageId: routePageId } = useParams();

  const handleDelete = async () => {
    if (!pageId) return;
    setIsDeleting(true);
    try {
      await removePage({ pageId });
      handleClose();
      setToast({
        type: "success",
        title: t("toast.success"),
        message: t("page_modals.delete.success"),
      });

      if (routePageId) {
        router.back();
      }
    } catch {
      setToast({
        type: "error",
        title: t("toast.error"),
        message: t("page_modals.delete.error"),
      });
    } finally {
      setIsDeleting(false);
    }
  };

  // the translated sentence marks the page name with <0>…</0>, so the name keeps its own styling
  const descriptionParts = t("page_modals.delete.description", { name: getPageName(name) }).split(/<0>|<\/0>/);

  if (!page || !page.id) return null;

  return (
    <ConfirmDialog
      handleClose={handleClose}
      handleSubmit={handleDelete}
      isSubmitting={isDeleting}
      isOpen={isOpen}
      title={t("page_modals.delete.title")}
      content={
        <>
          {descriptionParts[0]}
          <span className="font-medium break-words break-all text-primary">{descriptionParts[1]}</span>
          {descriptionParts[2]}
        </>
      }
    />
  );
});
