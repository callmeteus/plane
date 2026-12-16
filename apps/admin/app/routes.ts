/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { index, layout, route } from "@react-router/dev/routes";
import type { RouteConfig } from "@react-router/dev/routes";

export default [
  layout("./(all)/(home)/layout.tsx", [index("./(all)/(home)/page.tsx")]),
  layout("./(all)/(dashboard)/layout.tsx", [
    route("general", "./(all)/(dashboard)/general/page.tsx"),
    route("workspace", "./(all)/(dashboard)/workspace/page.tsx"),
    route("workspace/create", "./(all)/(dashboard)/workspace/create/page.tsx"),
    route("email", "./(all)/(dashboard)/email/page.tsx"),
    route("authentication", "./(all)/(dashboard)/authentication/page.tsx"),
    route("authentication/gitlab", "./(all)/(dashboard)/authentication/gitlab/page.tsx"),
    route("authentication/gitea", "./(all)/(dashboard)/authentication/gitea/page.tsx"),
    route("authentication/oidc", "./(all)/(dashboard)/authentication/oidc/page.tsx"),
    // moved to external-applications; kept as redirects (GitHub Apps created before the move redirect here)
    route("authentication/google", "./(all)/(dashboard)/authentication/google/page.tsx"),
    route("authentication/github", "./(all)/(dashboard)/authentication/github/page.tsx"),
    route("external-applications", "./(all)/(dashboard)/external-applications/page.tsx"),
    route("external-applications/google", "./(all)/(dashboard)/external-applications/google/page.tsx"),
    route("external-applications/github", "./(all)/(dashboard)/external-applications/github/page.tsx"),
    route("branding", "./(all)/(dashboard)/branding/page.tsx"),
    route("plugins", "./(all)/(dashboard)/plugins/page.tsx"),
    route("plugins/:pluginId", "./(all)/(dashboard)/plugins/[pluginId]/page.tsx"),
    route("ai", "./(all)/(dashboard)/ai/page.tsx"),
    route("image", "./(all)/(dashboard)/image/page.tsx"),
  ]),
  // Catch-all route for 404 handling - must be last
  route("*", "./components/404.tsx"),
] satisfies RouteConfig;
