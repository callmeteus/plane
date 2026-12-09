/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { TooltipProvider } from "@makeplane/propel/components/tooltip";
import { AttachOutline, LinkOutline } from "@makeplane/propel/icons";
// plane imports
import {
  EntityDetailWidgetToolbar,
  EntityDetailWidgetToolbarGroup,
  EntityDetailWidgetToolbarIconButton,
} from "@plane/blocks/entity-detail";
import { useTranslation } from "@plane/i18n";
import type { TIssueServiceType, TWorkItemWidgets } from "@plane/types";
// local imports
import { IssueAttachmentActionButton } from "./attachments";
import { GoogleDriveLogo, IssueGoogleDriveActionButton } from "./google-drive";
import { IssueLinksActionButton } from "./links";

type Props = {
  workspaceSlug: string;
  projectId: string;
  issueId: string;
  disabled: boolean;
  issueServiceType: TIssueServiceType;
  hideWidgets?: TWorkItemWidgets[];
};

export function IssueDetailWidgetActionButtons(props: Props) {
  const { workspaceSlug, projectId, issueId, disabled, issueServiceType, hideWidgets } = props;
  // translation
  const { t } = useTranslation();
  // derived values
  const showLinks = !hideWidgets?.includes("links");
  const showAttachments = !hideWidgets?.includes("attachments");

  return (
    <TooltipProvider>
      <EntityDetailWidgetToolbar aria-label={t("entity_detail_toolbar")}>
        {(showLinks || showAttachments) && (
          <EntityDetailWidgetToolbarGroup>
            {showLinks && (
              <IssueLinksActionButton
                tooltip={t("issue.add.link")}
                customButton={
                  <EntityDetailWidgetToolbarIconButton
                    icon={<LinkOutline className="size-3.5 shrink-0" />}
                    aria-label={t("issue.add.link")}
                  />
                }
                disabled={disabled}
                issueServiceType={issueServiceType}
              />
            )}
            {showAttachments && (
              <IssueAttachmentActionButton
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                tooltip={t("common.attach")}
                customButton={
                  <EntityDetailWidgetToolbarIconButton
                    icon={<AttachOutline className="size-3.5 shrink-0" />}
                    aria-label={t("common.attach")}
                  />
                }
                disabled={disabled}
                issueServiceType={issueServiceType}
              />
            )}
            {showLinks && (
              <IssueGoogleDriveActionButton
                workspaceSlug={workspaceSlug}
                projectId={projectId}
                issueId={issueId}
                customButton={
                  <EntityDetailWidgetToolbarIconButton
                    icon={<GoogleDriveLogo className="size-3.5 shrink-0" />}
                    aria-label={t("issue.links.drive.add_from_drive")}
                  />
                }
                disabled={disabled}
                issueServiceType={issueServiceType}
              />
            )}
          </EntityDetailWidgetToolbarGroup>
        )}
      </EntityDetailWidgetToolbar>
    </TooltipProvider>
  );
}
