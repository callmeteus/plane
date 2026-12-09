/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

/**
 * Google Drive Picker (developers.google.com/drive/picker).
 *
 * The instance admin turns it on in God Mode (Google page); the browser gets the API key, the app id (Google Cloud
 * project number) and the OAuth client id from the public instance config. The OAuth token comes from Google Identity
 * Services with the non-sensitive `drive.file` scope: the user only grants access to the files they pick.
 */

import { getGoogleDriveFileUrl } from "@plane/utils";

export type TDriveFile = {
  id: string;
  name: string;
  url: string;
  mimeType?: string;
  iconUrl?: string;
};

export type TGoogleDriveConfig = {
  apiKey: string;
  appId: string;
  clientId: string;
};

export type TDrivePickerOptions = {
  /** BCP 47 language for the Picker UI, e.g. "pt-BR". */
  locale?: string;
  /** Email to preselect in Google's account chooser. */
  loginHint?: string;
  /** Called once the user is signed in and the Picker is shown (e.g. to hide a modal dialog underneath it). */
  onPickerOpen?: () => void;
};

export const GOOGLE_DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file";

const GAPI_SCRIPT_URL = "https://apis.google.com/js/api.js";
const GIS_SCRIPT_URL = "https://accounts.google.com/gsi/client";
/** Ask for a new token this long before Google's expiry, so a picker never opens with a token about to lapse. */
const TOKEN_EXPIRY_MARGIN_MS = 60_000;

// --- Google globals ---------------------------------------------------------------------------------------------
// `window.google` is already typed for Google sign-in (google.d.ts), so these types are local and read through a cast.

type TTokenResponse = {
  access_token?: string;
  expires_in?: number | string;
  error?: string;
  error_description?: string;
};

type TTokenClientError = { type?: "popup_failed_to_open" | "popup_closed" | "unknown" | string; message?: string };

type TTokenClient = {
  requestAccessToken: (overrides?: {
    prompt?: "" | "none" | "consent" | "select_account";
    login_hint?: string;
  }) => void;
};

type TOAuth2Api = {
  initTokenClient: (config: {
    client_id: string;
    scope: string;
    callback: (response: TTokenResponse) => void;
    error_callback?: (error: TTokenClientError) => void;
    login_hint?: string;
  }) => TTokenClient;
};

type TPickerDocument = {
  id?: string;
  name?: string;
  url?: string;
  mimeType?: string;
  iconUrl?: string;
};

type TPickerResponse = {
  action?: string;
  docs?: TPickerDocument[];
};

type TDocsView = {
  setIncludeFolders: (include: boolean) => TDocsView;
  setSelectFolderEnabled: (enabled: boolean) => TDocsView;
  setOwnedByMe: (ownedByMe: boolean) => TDocsView;
  setEnableDrives: (enabled: boolean) => TDocsView;
};

type TPicker = { setVisible: (visible: boolean) => void; dispose: () => void };

type TPickerBuilder = {
  addView: (view: TDocsView) => TPickerBuilder;
  enableFeature: (feature: string) => TPickerBuilder;
  setOAuthToken: (token: string) => TPickerBuilder;
  setDeveloperKey: (key: string) => TPickerBuilder;
  setAppId: (appId: string) => TPickerBuilder;
  setLocale: (locale: string) => TPickerBuilder;
  setCallback: (callback: (response: TPickerResponse) => void) => TPickerBuilder;
  build: () => TPicker;
};

type TPickerApi = {
  PickerBuilder: new () => TPickerBuilder;
  DocsView: new (viewId?: string) => TDocsView;
  ViewId: { DOCS: string };
  Feature: { MULTISELECT_ENABLED: string; SUPPORT_DRIVES: string };
  Action: { PICKED: string; CANCEL: string };
};

type TGoogleWindow = {
  gapi?: { load: (libraries: string, callback: { callback: () => void; onerror: () => void }) => void };
  google?: { accounts?: { oauth2?: TOAuth2Api }; picker?: TPickerApi };
};

const googleWindow = (): TGoogleWindow => window as unknown as TGoogleWindow;

// --- Errors -----------------------------------------------------------------------------------------------------

/** The user closed the Google popup or the consent screen; not an error to report. */
export class DrivePickerCancelledError extends Error {
  constructor() {
    super("Google Drive picker was cancelled");
    this.name = "DrivePickerCancelledError";
  }
}

export const isDrivePickerCancelled = (error: unknown): boolean => error instanceof DrivePickerCancelledError;

// --- Script loading ---------------------------------------------------------------------------------------------

const scriptPromises = new Map<string, Promise<void>>();

const loadScript = (src: string): Promise<void> => {
  const existing = scriptPromises.get(src);
  if (existing) return existing;
  const promise = new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = src;
    script.async = true;
    script.defer = true;
    script.addEventListener("load", () => resolve());
    script.addEventListener("error", () => {
      scriptPromises.delete(src);
      script.remove();
      reject(new Error(`Failed to load ${src}`));
    });
    document.head.appendChild(script);
  });
  scriptPromises.set(src, promise);
  return promise;
};

let pickerApiPromise: Promise<TPickerApi> | undefined;

const loadPickerApi = (): Promise<TPickerApi> => {
  pickerApiPromise ??= loadScript(GAPI_SCRIPT_URL)
    .then(
      () =>
        new Promise<TPickerApi>((resolve, reject) => {
          const { gapi } = googleWindow();
          if (!gapi) {
            reject(new Error("Google API client is unavailable"));
            return;
          }
          gapi.load("picker", {
            callback: () => {
              const picker = googleWindow().google?.picker;
              if (picker) resolve(picker);
              else reject(new Error("Google Picker is unavailable"));
            },
            onerror: () => reject(new Error("Failed to load Google Picker")),
          });
        })
    )
    .catch((error: unknown) => {
      pickerApiPromise = undefined;
      throw error;
    });
  return pickerApiPromise;
};

const loadOAuth2Api = async (): Promise<TOAuth2Api> => {
  await loadScript(GIS_SCRIPT_URL);
  const oauth2 = googleWindow().google?.accounts?.oauth2;
  if (!oauth2) throw new Error("Google Identity Services is unavailable");
  return oauth2;
};

/** Loads Google's scripts ahead of the first click, so the sign-in popup opens right away and is not blocked. */
export const preloadGoogleDrivePicker = (): void => {
  void loadOAuth2Api().catch(() => undefined);
  void loadPickerApi().catch(() => undefined);
};

// --- OAuth token ------------------------------------------------------------------------------------------------

type TCachedToken = { clientId: string; accessToken: string; expiresAt: number };
type TPendingTokenRequest = { resolve: (response: TTokenResponse) => void; reject: (error: Error) => void };

let cachedToken: TCachedToken | undefined;
let tokenClient: { clientId: string; client: TTokenClient } | undefined;
/** The token request waiting for Google; a new request supersedes it (e.g. its popup was closed unnoticed). */
let pendingTokenRequest: TPendingTokenRequest | undefined;

const CONSENT_REQUIRED_ERRORS = new Set(["interaction_required", "consent_required", "login_required"]);

const getTokenClient = (oauth2: TOAuth2Api, clientId: string): TTokenClient => {
  if (tokenClient?.clientId === clientId) return tokenClient.client;
  const client = oauth2.initTokenClient({
    client_id: clientId,
    scope: GOOGLE_DRIVE_SCOPE,
    callback: (response) => {
      const pending = pendingTokenRequest;
      pendingTokenRequest = undefined;
      pending?.resolve(response);
    },
    error_callback: (error) => {
      const pending = pendingTokenRequest;
      pendingTokenRequest = undefined;
      if (error.type === "popup_closed") pending?.reject(new DrivePickerCancelledError());
      else pending?.reject(new Error(error.message || `Google sign-in failed (${error.type ?? "unknown"})`));
    },
  });
  tokenClient = { clientId, client };
  return client;
};

const requestToken = (client: TTokenClient, prompt: "" | "consent", loginHint?: string): Promise<TTokenResponse> =>
  new Promise((resolve, reject) => {
    pendingTokenRequest?.reject(new DrivePickerCancelledError());
    pendingTokenRequest = { resolve, reject };
    client.requestAccessToken({ prompt, ...(loginHint ? { login_hint: loginHint } : {}) });
  });

const getAccessToken = async (clientId: string, loginHint?: string): Promise<string> => {
  if (cachedToken && cachedToken.clientId === clientId && cachedToken.expiresAt > Date.now())
    return cachedToken.accessToken;

  const client = getTokenClient(await loadOAuth2Api(), clientId);

  // No forced prompt: Google skips the consent screen when the user already granted access, and shows it otherwise.
  let response = await requestToken(client, "", loginHint);
  if (response.error && CONSENT_REQUIRED_ERRORS.has(response.error))
    response = await requestToken(client, "consent", loginHint);

  if (response.error === "access_denied") throw new DrivePickerCancelledError();
  if (response.error || !response.access_token)
    throw new Error(response.error_description || response.error || "Google did not return an access token");

  const expiresInMs = Number(response.expires_in ?? 3600) * 1000;
  cachedToken = {
    clientId,
    accessToken: response.access_token,
    expiresAt: Date.now() + Math.max(expiresInMs - TOKEN_EXPIRY_MARGIN_MS, 0),
  };
  return response.access_token;
};

// --- Picker -----------------------------------------------------------------------------------------------------

const toDriveFile = (doc: TPickerDocument): TDriveFile | undefined => {
  if (!doc.id) return undefined;
  const url = getGoogleDriveFileUrl({ id: doc.id, url: doc.url, mimeType: doc.mimeType });
  return { id: doc.id, name: doc.name || url, url, mimeType: doc.mimeType, iconUrl: doc.iconUrl };
};

/**
 * Opens the Google Drive Picker and resolves with the picked files (an empty list when the user cancels).
 * Signs the user in to Google first when there is no valid token in memory.
 */
export const pickGoogleDriveFiles = async (
  config: TGoogleDriveConfig,
  options: TDrivePickerOptions = {}
): Promise<TDriveFile[]> => {
  let token: string;
  let picker: TPickerApi;
  try {
    [token, picker] = await Promise.all([getAccessToken(config.clientId, options.loginHint), loadPickerApi()]);
  } catch (error) {
    if (isDrivePickerCancelled(error)) return [];
    throw error;
  }

  return new Promise<TDriveFile[]>((resolve, reject) => {
    try {
      // My Drive with folders, files shared with me, and shared drives
      const myDrive = new picker.DocsView(picker.ViewId.DOCS).setIncludeFolders(true).setSelectFolderEnabled(true);
      const sharedWithMe = new picker.DocsView(picker.ViewId.DOCS).setOwnedByMe(false);
      const sharedDrives = new picker.DocsView(picker.ViewId.DOCS)
        .setEnableDrives(true)
        .setIncludeFolders(true)
        .setSelectFolderEnabled(true);

      let builder = new picker.PickerBuilder()
        .addView(myDrive)
        .addView(sharedWithMe)
        .addView(sharedDrives)
        .enableFeature(picker.Feature.MULTISELECT_ENABLED)
        .enableFeature(picker.Feature.SUPPORT_DRIVES)
        .setOAuthToken(token)
        .setDeveloperKey(config.apiKey)
        .setAppId(config.appId);
      if (options.locale) builder = builder.setLocale(options.locale);

      const instance = builder
        .setCallback((response) => {
          if (response.action === picker.Action.CANCEL) {
            instance.dispose();
            resolve([]);
          } else if (response.action === picker.Action.PICKED) {
            instance.dispose();
            resolve((response.docs ?? []).map(toDriveFile).filter((file): file is TDriveFile => !!file));
          }
        })
        .build();
      instance.setVisible(true);
      options.onPickerOpen?.();
    } catch (error) {
      reject(error instanceof Error ? error : new Error("Failed to open Google Drive"));
    }
  });
};
