/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
// plane imports
import { setToast } from "@plane/blocks/toast";
import { useTranslation } from "@plane/i18n";
import type { TIssueServiceType } from "@plane/types";
// hooks
import { useIssueDetail } from "@/hooks/store/use-issue-detail";
import { useInstance } from "@/hooks/store/use-instance";
import { useUser } from "@/hooks/store/user";
// lib
import { pickGoogleDriveFiles, preloadGoogleDrivePicker } from "@/lib/drive-picker";
import type { TDriveFile, TGoogleDriveConfig } from "@/lib/drive-picker";

/** Plane's language codes that differ from the ones the Google Picker expects. */
const PICKER_LOCALES: Record<string, string> = { ua: "uk", "ka-ge": "ka", "vi-VN": "vi", "tr-TR": "tr" };

/**
 * The Google Drive Picker, when the instance admin turned it on in God Mode. Errors are shown as a toast; a closed
 * popup or picker resolves with no files. `isPickerOpen` is true while the Picker is on screen (not during Google
 * sign-in, whose popup may close without notice; a new click then simply starts over).
 */
export const useGoogleDrivePicker = () => {
  const { t, currentLocale } = useTranslation();
  const { config } = useInstance();
  const { data: currentUser } = useUser();
  const [isPickerOpen, setIsPickerOpen] = useState(false);

  const isEnabled = !!config?.is_google_drive_enabled;
  const apiKey = config?.google_drive_api_key;
  const appId = config?.google_drive_app_id;
  const clientId = config?.google_drive_client_id;
  const driveConfig: TGoogleDriveConfig | undefined = useMemo(
    () => (isEnabled && apiKey && appId && clientId ? { apiKey, appId, clientId } : undefined),
    [isEnabled, apiKey, appId, clientId]
  );

  useEffect(() => {
    if (driveConfig) preloadGoogleDrivePicker();
  }, [driveConfig]);

  const loginHint = currentUser?.email;
  const pickFiles = useCallback(async (): Promise<TDriveFile[]> => {
    if (!driveConfig) return [];
    try {
      return await pickGoogleDriveFiles(driveConfig, {
        locale: PICKER_LOCALES[currentLocale] ?? currentLocale,
        loginHint,
        onPickerOpen: () => setIsPickerOpen(true),
      });
    } catch (error) {
      console.error("Google Drive picker failed", error);
      setToast({
        type: "error",
        title: t("issue.links.drive.open_failed_title"),
        message: t("issue.links.drive.open_failed_message"),
      });
      return [];
    } finally {
      setIsPickerOpen(false);
    }
  }, [driveConfig, currentLocale, loginHint, t]);

  return { isEnabled: !!driveConfig, isPickerOpen, pickFiles };
};

/**
 * Picks files from Google Drive and adds each one to the work item as a link titled with the file name. The files
 * stay in Drive; the Links section opens to show them with their preview (`createLink` also refreshes the activity).
 */
export const useAddGoogleDriveLinks = (
  workspaceSlug: string,
  projectId: string,
  issueId: string,
  issueServiceType: TIssueServiceType
) => {
  const { t } = useTranslation();
  const { isEnabled, pickFiles } = useGoogleDrivePicker();
  const { createLink, setLastWidgetAction } = useIssueDetail(issueServiceType);
  const [isAdding, setIsAdding] = useState(false);

  const addFromGoogleDrive = useCallback(async () => {
    const files = await pickFiles();
    if (files.length === 0 || !workspaceSlug || !projectId || !issueId) return;

    setIsAdding(true);
    try {
      let added = 0;
      for (const file of files) {
        try {
          // oxlint-disable-next-line no-await-in-loop -- links are created in the order they were picked
          await createLink(workspaceSlug, projectId, issueId, { url: file.url, title: file.name });
          added += 1;
        } catch (error) {
          console.error("Failed to add Google Drive link", error);
        }
      }
      const failed = files.length - added;
      if (added > 0) {
        setToast({
          type: "success",
          title: t("issue.links.drive.added_title"),
          message: t("issue.links.drive.added_message", { count: added }),
        });
        setLastWidgetAction("links");
      }
      if (failed > 0) {
        setToast({
          type: "error",
          title: t("issue.links.toast.create_failed_title"),
          message: t("issue.links.drive.add_failed_message", { count: failed }),
        });
      }
    } finally {
      setIsAdding(false);
    }
  }, [pickFiles, workspaceSlug, projectId, issueId, createLink, setLastWidgetAction, t]);

  return { isEnabled, isAdding, addFromGoogleDrive };
};
