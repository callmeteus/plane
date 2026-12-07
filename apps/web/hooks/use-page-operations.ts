/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useMemo } from "react";
// plane imports
import { IS_FAVORITE_MENU_OPEN } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
import { setToast } from "@plane/blocks/toast";
import { EPageAccess } from "@plane/types";
import { copyUrlToClipboard } from "@plane/utils";
// hooks
import { useCollaborativePageActions } from "@/hooks/use-collaborative-page-actions";
// store types
import type { TPageInstance } from "@/store/pages/base-page";
// local storage
import useLocalStorage from "./use-local-storage";

export type TPageOperations = {
  toggleLock: () => void;
  toggleAccess: () => void;
  toggleFavorite: () => void;
  openInNewTab: () => void;
  copyLink: () => void;
  duplicate: () => void;
  toggleArchive: () => void;
};

type Props = {
  page: TPageInstance;
};

export const usePageOperations = (
  props: Props
): {
  pageOperations: TPageOperations;
} => {
  const { page } = props;
  // translation
  const { t } = useTranslation();
  // derived values
  const {
    access,
    addToFavorites,
    archived_at,
    duplicate,
    is_favorite,
    is_locked,
    getRedirectionLink,
    removePageFromFavorites,
  } = page;
  // collaborative actions
  const { executeCollaborativeAction } = useCollaborativePageActions(props);
  // local storage
  const { setValue: toggleFavoriteMenu, storedValue: isFavoriteMenuOpen } = useLocalStorage<boolean>(
    IS_FAVORITE_MENU_OPEN,
    false
  );
  // page operations
  const pageOperations: TPageOperations = useMemo(() => {
    const pageLink = getRedirectionLink();

    return {
      copyLink: async () => {
        await copyUrlToClipboard(pageLink);
        setToast({
          type: "success",
          title: t("workspace_views.toasts.link_copied"),
          message: t("wiki_collections.list.page_link_copied"),
        });
      },
      duplicate: async () => {
        try {
          await duplicate();
          setToast({
            type: "success",
            title: t("toast.success"),
            message: t("page_operations.duplicate.success"),
          });
        } catch (_error) {
          setToast({
            type: "error",
            title: t("toast.error"),
            message: t("page_operations.duplicate.error"),
          });
        }
      },
      move: async () => {},
      openInNewTab: () => window.open(pageLink, "_blank"),
      toggleAccess: async () => {
        const isMakingPrivate = access === EPageAccess.PUBLIC;
        try {
          if (access === EPageAccess.PUBLIC)
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "make-private" });
          else await executeCollaborativeAction({ type: "sendMessageToServer", message: "make-public" });
          setToast({
            type: "success",
            title: t("toast.success"),
            message: isMakingPrivate
              ? t("page_operations.access.marked_private")
              : t("page_operations.access.marked_public"),
          });
        } catch (_error) {
          setToast({
            type: "error",
            title: t("toast.error"),
            message: isMakingPrivate
              ? t("page_operations.access.failed_private")
              : t("page_operations.access.failed_public"),
          });
        }
      },
      toggleArchive: async () => {
        if (archived_at) {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "unarchive" });
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.restore.success"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.restore.error"),
            });
          }
        } else {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "archive" });
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.archive.success"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.archive.error"),
            });
          }
        }
      },
      toggleFavorite: async () => {
        if (is_favorite) {
          try {
            await removePageFromFavorites();
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.favorite.removed"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.favorite.remove_error"),
            });
          }
        } else {
          try {
            await addToFavorites();
            if (!isFavoriteMenuOpen) toggleFavoriteMenu(true);
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.favorite.added"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.favorite.add_error"),
            });
          }
        }
      },
      toggleLock: async () => {
        if (is_locked) {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "unlock" });
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.unlock.success"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.unlock.error"),
            });
          }
        } else {
          try {
            await executeCollaborativeAction({ type: "sendMessageToServer", message: "lock" });
            setToast({
              type: "success",
              title: t("toast.success"),
              message: t("page_operations.lock.success"),
            });
          } catch (_error) {
            setToast({
              type: "error",
              title: t("toast.error"),
              message: t("page_operations.lock.error"),
            });
          }
        }
      },
    };
  }, [
    access,
    t,
    addToFavorites,
    archived_at,
    duplicate,
    executeCollaborativeAction,
    getRedirectionLink,
    is_favorite,
    is_locked,
    isFavoriteMenuOpen,
    removePageFromFavorites,
    toggleFavoriteMenu,
  ]);
  return {
    pageOperations,
  };
};
