/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { cloneElement } from "react";
import { observer } from "mobx-react";
import { IconButton } from "@makeplane/propel/components/icon-button";
import { Tooltip } from "@makeplane/propel/components/tooltip";
// plane imports
import { useTranslation } from "@plane/i18n";
import type { TIssueServiceType } from "@plane/types";
// hooks
import { useAddGoogleDriveLinks } from "@/hooks/use-google-drive-picker";
// local imports
import { GoogleDriveLogo } from "./google-drive-logo";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  /** Rendered as the button itself; receives the click handler and `disabled`. */
  customButton?: React.ReactElement<React.ComponentPropsWithoutRef<"button">>;
  disabled?: boolean;
  issueServiceType: TIssueServiceType;
};

/**
 * "Add from Google Drive": picks Drive files and adds them to the work item as links with a preview. Renders nothing
 * unless the instance admin turned Google Drive on.
 */
export const IssueGoogleDriveActionButton = observer(function IssueGoogleDriveActionButton(props: Props) {
  const { workspaceSlug, projectId, issueId, customButton, disabled = false, issueServiceType } = props;
  const { t } = useTranslation();
  const { isEnabled, isAdding, addFromGoogleDrive } = useAddGoogleDriveLinks(
    workspaceSlug,
    projectId,
    issueId,
    issueServiceType
  );

  if (!isEnabled) return null;

  const label = t("issue.links.drive.add_from_drive");
  const handleOnClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    void addFromGoogleDrive();
  };

  const button = customButton ? (
    cloneElement(customButton, { onClick: handleOnClick, disabled: disabled || isAdding })
  ) : (
    <IconButton
      type="button"
      variant="ghost"
      size="sm"
      aria-label={label}
      onClick={handleOnClick}
      disabled={disabled || isAdding}
      icon={<GoogleDriveLogo className="size-3.5" />}
    />
  );

  return <Tooltip label={label}>{button}</Tooltip>;
});
