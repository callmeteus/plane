/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { Outlet } from "react-router";
// plane imports
import { EIssuesStoreType } from "@plane/types";
// components
import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { IssuesHeader } from "@/components/issues/header";
// local imports
import { ProjectIssuesMobileHeader } from "../issues/(list)/mobile-header";

export default function ProjectBacklogLayout() {
  return (
    <>
      <AppHeader
        header={<IssuesHeader storeType={EIssuesStoreType.BACKLOG} />}
        mobileHeader={<ProjectIssuesMobileHeader storeType={EIssuesStoreType.BACKLOG} />}
      />
      <ContentWrapper>
        <Outlet />
      </ContentWrapper>
    </>
  );
}
