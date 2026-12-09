/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TCoreInstanceAuthenticationModeKeys =
  | "unique-codes"
  | "passwords-login"
  | "google"
  | "github"
  | "gitlab"
  | "gitea"
  | "oidc";

export type TInstanceAuthenticationModeKeys = TCoreInstanceAuthenticationModeKeys;

export type TInstanceAuthenticationModes = {
  key: TInstanceAuthenticationModeKeys;
  name: string;
  description: string;
  icon: React.ReactNode;
  config: React.ReactNode;
  enabledConfigKey: TInstanceAuthenticationMethodKeys;
  unavailable?: boolean;
};

export type TInstanceAuthenticationMethodKeys =
  | "ENABLE_SIGNUP"
  | "ENABLE_MAGIC_LINK_LOGIN"
  | "ENABLE_EMAIL_PASSWORD"
  | "IS_GOOGLE_ENABLED"
  | "IS_GITHUB_ENABLED"
  | "IS_GITLAB_ENABLED"
  | "IS_GITEA_ENABLED"
  | "IS_OIDC_ENABLED";

/** Google Drive Picker settings (External applications → Google), switched on separately from the login. */
export type TInstanceGoogleDriveConfigurationKeys =
  | "IS_GOOGLE_DRIVE_ENABLED"
  | "GOOGLE_DRIVE_API_KEY"
  | "GOOGLE_DRIVE_APP_ID";

export type TInstanceGoogleAuthenticationConfigurationKeys =
  | "GOOGLE_CLIENT_ID"
  | "GOOGLE_CLIENT_SECRET"
  | "ENABLE_GOOGLE_SYNC"
  | TInstanceGoogleDriveConfigurationKeys;

export type TInstanceGithubAuthenticationConfigurationKeys =
  | "GITHUB_CLIENT_ID"
  | "GITHUB_CLIENT_SECRET"
  | "GITHUB_ORGANIZATION_ID"
  | "ENABLE_GITHUB_SYNC";

// Public details of the GitHub App created from God Mode (its private key and webhook
// secret never leave the server)
export type TInstanceGithubAppConfigurationKeys =
  | "GITHUB_APP_ID"
  | "GITHUB_APP_SLUG"
  | "GITHUB_APP_HTML_URL"
  | "GITHUB_APP_OWNER"
  | "GITHUB_APP_CLIENT_ID";

export type TInstanceGithubAppTarget = "user" | "organization";

export type TInstanceGithubAppManifestRequest = {
  target: TInstanceGithubAppTarget;
  /** Organization login, required when `target` is "organization". */
  organization?: string;
  /** App name on GitHub (globally unique, at most 34 characters). Defaults to "Plane <host>". */
  name?: string;
  /** Public apps can be installed and authorized by anyone on GitHub. */
  public?: boolean;
};

export type TInstanceGithubAppManifest = {
  name: string;
  url: string;
  hook_attributes: { url: string; active: boolean };
  redirect_url: string;
  callback_urls: string[];
  setup_url: string;
  setup_on_update: boolean;
  public: boolean;
  request_oauth_on_install: boolean;
  default_permissions: Record<string, "read" | "write">;
  default_events: string[];
};

export type TInstanceGithubAppManifestResponse = {
  manifest: TInstanceGithubAppManifest;
  /** One-time state bound to the admin; GitHub sends it back with the code. */
  state: string;
  /** github.com URL the manifest form is POSTed to. */
  url: string;
};

export type TInstanceGithubApp = {
  is_configured: boolean;
  app_id: string;
  slug: string;
  html_url: string;
  owner: string;
  owner_type: string;
  permissions_url: string;
  client_id: string;
  /** The login runs on the app's OAuth client id/secret. */
  login_uses_app: boolean;
};

export type TInstanceGitlabAuthenticationConfigurationKeys =
  | "GITLAB_HOST"
  | "GITLAB_CLIENT_ID"
  | "GITLAB_CLIENT_SECRET"
  | "ENABLE_GITLAB_SYNC";

export type TInstanceGiteaAuthenticationConfigurationKeys =
  | "GITEA_HOST"
  | "GITEA_CLIENT_ID"
  | "GITEA_CLIENT_SECRET"
  | "ENABLE_GITEA_SYNC";

export type TInstanceOidcAuthenticationConfigurationKeys =
  | "OIDC_PROVIDER_NAME"
  | "OIDC_ISSUER_URL"
  | "OIDC_CLIENT_ID"
  | "OIDC_CLIENT_SECRET"
  | "OIDC_ALLOW_SIGNUP"
  | "ENABLE_OIDC_SYNC"
  | "OIDC_GROUPS_CLAIM";

export type TInstanceAuthenticationConfigurationKeys =
  | TInstanceGoogleAuthenticationConfigurationKeys
  | TInstanceGithubAuthenticationConfigurationKeys
  | TInstanceGithubAppConfigurationKeys
  | TInstanceGitlabAuthenticationConfigurationKeys
  | TInstanceGiteaAuthenticationConfigurationKeys
  | TInstanceOidcAuthenticationConfigurationKeys;

export type TInstanceAuthenticationKeys = TInstanceAuthenticationMethodKeys | TInstanceAuthenticationConfigurationKeys;

export type TGetBaseAuthenticationModeProps = {
  disabled: boolean;
  updateConfig: (key: TInstanceAuthenticationMethodKeys, value: string) => void;
  resolvedTheme: string | undefined;
};

export type TOAuthOption = {
  id: string;
  text: string;
  icon: React.ReactNode;
  onClick: () => void;
  enabled?: boolean;
};

export type TOAuthConfigs = {
  isOAuthEnabled: boolean;
  oAuthOptions: TOAuthOption[];
};

export type TCoreLoginMediums = "email" | "magic-code" | "github" | "gitlab" | "google" | "gitea" | "oidc";
