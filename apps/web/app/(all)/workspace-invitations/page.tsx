/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import useSWR from "swr";
// plane imports
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { useTranslation } from "@plane/i18n";
// components
import { LogoSpinner } from "@/components/common/logo-spinner";
// constants
import { WORKSPACE_INVITATION } from "@plane/constants";
// helpers
import { EPageTypes } from "@/helpers/authentication.helper";
// hooks
import { useInstance } from "@/hooks/store/use-instance";
import { useUser } from "@/hooks/store/user";
import { useAppRouter } from "@/hooks/use-app-router";
import { useBranding } from "@/hooks/use-branding";
// wrappers
import { AuthenticationWrapper } from "@/lib/wrappers/authentication-wrapper";
import { WorkspaceService } from "@/services/workspace.service";
// services

// service initialization
const workspaceService = new WorkspaceService();

function WorkspaceInvitationPage() {
  // router
  const router = useAppRouter();
  // query params
  const searchParams = useSearchParams();
  const invitation_id = searchParams.get("invitation_id");
  const slug = searchParams.get("slug");
  const token = searchParams.get("token");
  // store hooks
  const { data: currentUser } = useUser();
  const { config } = useInstance();
  // plane hooks
  const { t } = useTranslation();
  const { name: brandName } = useBranding();

  const { data: invitationDetail, error } = useSWR(
    invitation_id && slug && WORKSPACE_INVITATION(invitation_id.toString()),
    invitation_id && slug
      ? () => workspaceService.getWorkspaceInvitation(slug.toString(), invitation_id.toString())
      : null
  );

  const handleAccept = () => {
    if (!invitationDetail) return;
    workspaceService
      .joinWorkspace(invitationDetail.workspace.slug, invitationDetail.id, {
        accepted: true,
        token: token,
      })
      .then(() => {
        if (invitationDetail.email === currentUser?.email) {
          router.push(`/${invitationDetail.workspace.slug}`);
        } else {
          router.push("/");
        }
        return;
      })
      .catch((err: unknown) => console.error(err));
  };

  const handleReject = () => {
    if (!invitationDetail || !token) return;
    void workspaceService
      .joinWorkspace(invitationDetail.workspace.slug, invitationDetail.id, {
        accepted: false,
        token: token,
      })
      .then(() => {
        router.push("/");
        return;
      })
      .catch((err: unknown) => console.error(err));
  };

  return (
    <AuthenticationWrapper pageType={EPageTypes.PUBLIC}>
      <div className="flex h-full w-full flex-col items-center justify-center px-3">
        {invitationDetail && !invitationDetail.responded_at ? (
          error ? (
            <EmptyStateDetailed
              align="center"
              assetKey="invalid-link"
              assetClassName="size-40"
              title={t("workspace_invitation.not_found_title")}
            />
          ) : (
            <EmptyStateDetailed
              align="center"
              assetKey="inbox"
              title={t("workspace_invitation.invited_title", { workspace: invitationDetail.workspace.name })}
              description={t("workspace_invitation.description", { brand: brandName })}
              actions={[
                { label: t("workspace_invitation.accept"), variant: "primary", onClick: handleAccept },
                { label: t("workspace_invitation.ignore"), variant: "secondary", onClick: handleReject },
              ]}
            />
          )
        ) : error || invitationDetail?.responded_at ? (
          invitationDetail?.accepted ? (
            <EmptyStateDetailed
              align="center"
              assetKey="project"
              title={t("workspace_invitation.already_member_title", { workspace: invitationDetail.workspace.name })}
              description={t("workspace_invitation.description", { brand: brandName })}
              customButton={
                <Button
                  variant="primary"
                  size="lg"
                  stretch="auto"
                  label={t("workspace_invitation.continue_to_home")}
                  nativeButton={false}
                  render={<Link href="/" />}
                />
              }
            />
          ) : (
            <EmptyStateDetailed
              align="center"
              assetKey="invalid-link"
              title={t("workspace_invitation.inactive_title")}
              description={t("workspace_invitation.description", { brand: brandName })}
              customButton={
                <div className="flex flex-col items-center gap-4">
                  <Button
                    variant="primary"
                    size="lg"
                    stretch="auto"
                    label={
                      !currentUser
                        ? t("workspace_invitation.sign_in_to_continue")
                        : t("workspace_invitation.continue_to_home")
                    }
                    nativeButton={false}
                    render={<Link href="/" />}
                  />
                  <div className="flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
                    {config?.show_plane_github_links && (
                      <AnchorButton
                        variant="secondary"
                        size="md"
                        href="https://github.com/makeplane"
                        external
                        label={t("home.star_us_on_github")}
                      />
                    )}
                    <AnchorButton
                      variant="secondary"
                      size="md"
                      href="https://forum.plane.so"
                      external
                      label={t("workspace_invitation.join_community")}
                    />
                    <AnchorButton
                      variant="secondary"
                      size="md"
                      render={<Link href="/" />}
                      label={t("workspace_invitation.start_empty_project")}
                    />
                  </div>
                </div>
              }
            />
          )
        ) : (
          <div className="flex h-full w-full items-center justify-center">
            <LogoSpinner />
          </div>
        )}
      </div>
    </AuthenticationWrapper>
  );
}

export default observer(WorkspaceInvitationPage);
