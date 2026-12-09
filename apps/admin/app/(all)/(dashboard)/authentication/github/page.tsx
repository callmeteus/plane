/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { redirect } from "react-router";
import type { Route } from "./+types/page";

// GitHub moved from Authentication to External applications. GitHub Apps created before the move still send the
// manifest flow back here with ?code=&state=, so the query string is kept.
export const clientLoader = ({ request }: Route.ClientLoaderArgs) => {
  const { search } = new URL(request.url);
  throw redirect(`/external-applications/github${search}`);
};

export default function GithubAuthenticationRedirect() {
  return null;
}
