/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import useSWR from "swr";
import { WorkspaceAvatar } from "@makeplane/propel/components/workspace-avatar";
import { useTranslation } from "@plane/i18n";
import type { IWorkspaceMemberInvitation } from "@plane/types";
import { getFileURL } from "@plane/utils";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
// helpers
import { EAuthModes, EAuthSteps } from "@/helpers/authentication.helper";
// hooks
import { useBranding } from "@/hooks/use-branding";
// services
import { WorkspaceService } from "@/services/workspace.service";

type TAuthHeader = {
  workspaceSlug: string | undefined;
  invitationId: string | undefined;
  invitationEmail: string | undefined;
  authMode: EAuthModes;
  currentAuthStep: EAuthSteps;
};

// translation keys for the default header and sub-header of each step
const Titles = {
  [EAuthModes.SIGN_IN]: {
    [EAuthSteps.EMAIL]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_in_subheader",
    },
    [EAuthSteps.PASSWORD]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_in_subheader",
    },
    [EAuthSteps.UNIQUE_CODE]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_in_subheader",
    },
  },
  [EAuthModes.SIGN_UP]: {
    [EAuthSteps.EMAIL]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_up_subheader",
    },
    [EAuthSteps.PASSWORD]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_up_subheader",
    },
    [EAuthSteps.UNIQUE_CODE]: {
      header: "auth.auth_header.default_title",
      subHeader: "auth.auth_header.sign_up_subheader",
    },
  },
};

const workSpaceService = new WorkspaceService();

export const AuthHeader = observer(function AuthHeader(props: TAuthHeader) {
  const { workspaceSlug, invitationId, invitationEmail, authMode, currentAuthStep } = props;
  // plane imports
  const { t } = useTranslation();
  const { name: brandName } = useBranding();

  const { data: invitation, isLoading } = useSWR(
    workspaceSlug && invitationId ? `WORKSPACE_INVITATION_${workspaceSlug}_${invitationId}` : null,
    async () => workspaceSlug && invitationId && workSpaceService.getWorkspaceInvitation(workspaceSlug, invitationId),
    {
      revalidateOnFocus: false,
      shouldRetryOnError: false,
    }
  );

  const getHeaderSubHeader = (
    step: EAuthSteps,
    mode: EAuthModes,
    invitationData: IWorkspaceMemberInvitation | undefined,
    email: string | undefined
  ) => {
    if (invitationData && email && invitationData.email === email && invitationData.workspace) {
      const workspace = invitationData.workspace;
      return {
        header: (
          <div className="relative inline-flex items-center gap-2">
            {t("common.join")}{" "}
            <WorkspaceAvatar size="xl" src={getFileURL(workspace?.logo_url ?? "")} alt={workspace?.name} aria-hidden />{" "}
            {workspace.name}
          </div>
        ),
        subHeader: mode == EAuthModes.SIGN_UP ? t("auth.sign_up.header.label") : t("auth.sign_in.header.label"),
      };
    }

    return {
      header: t(Titles[mode][step].header, { brand: brandName }),
      subHeader: t(Titles[mode][step].subHeader, { brand: brandName }),
    };
  };

  const { header, subHeader } = getHeaderSubHeader(currentAuthStep, authMode, invitation || undefined, invitationEmail);

  if (isLoading)
    return (
      <div className="flex h-full w-full items-center justify-center">
        <LogoSpinner />
      </div>
    );

  return <AuthHeaderBase subHeader={subHeader} header={header} />;
});

type TAuthHeaderBase = {
  header: React.ReactNode;
  subHeader: string;
};

export function AuthHeaderBase(props: TAuthHeaderBase) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-h4-semibold text-primary">{props.header}</span>
      <span className="text-h4-semibold text-placeholder">{props.subHeader}</span>
    </div>
  );
}
