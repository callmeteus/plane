/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IFormattedInstanceConfiguration } from "@plane/types";

/** Log in with GitHub needs a saved client id and secret, from the GitHub App or from an OAuth App. */
export const hasGithubLoginCredentials = (config: Partial<IFormattedInstanceConfiguration> | undefined): boolean =>
  Boolean(config?.GITHUB_CLIENT_ID?.trim()) && Boolean(config?.GITHUB_CLIENT_SECRET?.trim());

/** The GitHub App's OAuth credentials are written to GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET when it is created. */
export const isGithubLoginUsingApp = (config: Partial<IFormattedInstanceConfiguration> | undefined): boolean =>
  Boolean(config?.GITHUB_APP_CLIENT_ID) && config?.GITHUB_APP_CLIENT_ID === config?.GITHUB_CLIENT_ID;
