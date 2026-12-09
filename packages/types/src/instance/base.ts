/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IUserLite } from "../users";
import type {
  TInstanceAIConfigurationKeys,
  TInstanceEmailConfigurationKeys,
  TInstanceImageConfigurationKeys,
  TInstanceAuthenticationKeys,
  TInstanceWorkspaceConfigurationKeys,
  TCoreLoginMediums,
} from "./";
import type { TExtendedLoginMediums } from "./auth-ee";

export interface IInstanceInfo {
  instance: IInstance;
  config: IInstanceConfig;
}

export interface IInstance {
  id: string;
  created_at: string;
  updated_at: string;
  instance_name: string | undefined;
  whitelist_emails: string | undefined;
  instance_id: string | undefined;
  license_key: string | undefined;
  current_version: string | undefined;
  latest_version: string | undefined;
  last_checked_at: string | undefined;
  namespace: string | undefined;
  is_telemetry_enabled: boolean;
  is_support_required: boolean;
  is_activated: boolean;
  is_setup_done: boolean;
  is_signup_screen_visited: boolean;
  user_count: number | undefined;
  is_verified: boolean;
  created_by: string | undefined;
  updated_by: string | undefined;
  workspaces_exist: boolean;
}

/** Image slots of the instance branding (God Mode → Branding). */
export type TInstanceBrandingSlot = "favicon" | "logo_light" | "logo_dark" | "app_icon";

/** Product name, tagline and images set in God Mode → Branding; an image URL is null when the slot is unset. */
export interface IInstanceBranding {
  /** Product name shown in titles and copy; "Plane" by default. */
  name: string;
  /** Optional tagline appended to the default document title ("<name> | <tagline>"). */
  tagline: string;
  favicon_url: string | null;
  /** Logo for light backgrounds. */
  logo_light_url: string | null;
  /** Logo for dark backgrounds. */
  logo_dark_url: string | null;
  /** Square PNG used as apple-touch-icon / home-screen icon. */
  app_icon_url: string | null;
}

export interface IInstanceConfig {
  enable_signup: boolean;
  is_workspace_creation_disabled: boolean;
  is_google_enabled: boolean;
  is_github_enabled: boolean;
  is_gitlab_enabled: boolean;
  is_gitea_enabled: boolean;
  is_oidc_enabled: boolean;
  /** Label for the generic OIDC login button ("Continue with <name>"); falls back to "OIDC". */
  oidc_provider_name: string;
  is_magic_login_enabled: boolean;
  is_email_password_enabled: boolean;
  /** Show the "Star us on GitHub" button and links to Plane's GitHub repository (off by default). */
  show_plane_github_links: boolean;
  /** Members can attach Google Drive files: switched on and the API key, app id and OAuth client id are all set. */
  is_google_drive_enabled: boolean;
  /** Browser API key for the Google Picker (only sent while Drive is enabled). */
  google_drive_api_key?: string;
  /** Google Cloud project number the Picker runs as (only sent while Drive is enabled). */
  google_drive_app_id?: string;
  /** Public OAuth client id (the Google login client) used to get a Drive token (only sent while Drive is enabled). */
  google_drive_client_id?: string;
  github_app_name: string | undefined;
  slack_client_id: string | undefined;
  has_unsplash_configured: boolean;
  has_llm_configured: boolean;
  file_size_limit: number | undefined;
  is_smtp_configured: boolean;
  app_base_url: string | undefined;
  space_base_url: string | undefined;
  admin_base_url: string | undefined;
  is_self_managed: boolean;
  instance_changelog_url?: string;
  /** Product name, tagline and images; missing on API versions without branding. */
  branding?: IInstanceBranding;
}

export interface IInstanceAdmin {
  created_at: string;
  created_by: string;
  id: string;
  instance: string;
  role: string;
  updated_at: string;
  updated_by: string;
  user: string;
  user_detail: IUserLite;
}

export type TInstanceGeneralConfigurationKeys = "SHOW_PLANE_GITHUB_LINKS";

export type TInstanceBrandingConfigurationKeys = "BRAND_NAME" | "BRAND_TAGLINE";

export type TInstanceConfigurationKeys =
  | TInstanceGeneralConfigurationKeys
  | TInstanceBrandingConfigurationKeys
  | TInstanceAIConfigurationKeys
  | TInstanceEmailConfigurationKeys
  | TInstanceImageConfigurationKeys
  | TInstanceAuthenticationKeys
  | TInstanceWorkspaceConfigurationKeys;

export interface IInstanceConfiguration {
  id: string;
  created_at: string;
  updated_at: string;
  key: TInstanceConfigurationKeys;
  value: string;
  created_by: string | null;
  updated_by: string | null;
}

export type IFormattedInstanceConfiguration = {
  [key in TInstanceConfigurationKeys]: string;
};

export type TLoginMediums = TCoreLoginMediums | TExtendedLoginMediums;
