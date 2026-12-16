/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { API_BASE_URL } from "@plane/constants";
import type {
  IFormattedInstanceConfiguration,
  IInstance,
  IInstanceBranding,
  IInstanceAdmin,
  IInstanceConfiguration,
  IInstanceInfo,
  TInstancePlugin,
  TInstancePluginDetail,
  TInstancePluginUpdate,
  TInstancePluginWorkspace,
  TInstanceGithubApp,
  TInstanceGithubAppManifestRequest,
  TInstanceBrandingSlot,
  TInstanceGithubAppManifestResponse,
  TFileSignedURLResponse,
  TPage,
} from "@plane/types";
// api service
import { APIService } from "../api.service";
import { FileUploadService } from "../file/file-upload.service";
import { generateFileUploadPayload, getFileMetaDataForUpload } from "../file/helper";

/**
 * Service class for managing instance-related operations
 * Handles retrieval of instance information and changelog
 * @extends {APIService}
 */
export class InstanceService extends APIService {
  /**
   * Creates an instance of InstanceService
   * Initializes the service with the base API URL
   */
  constructor() {
    super(API_BASE_URL);
  }

  /**
   * Retrieves information about the current instance
   * @returns {Promise<IInstanceInfo>} Promise resolving to instance information
   * @throws {Error} If the API request fails
   * @remarks This method uses the validateStatus: null option to bypass interceptors for unauthorized errors.
   */
  async info(): Promise<IInstanceInfo> {
    return this.get("/api/instances/", { validateStatus: null })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the changelog for the current instance
   * @returns {Promise<TPage>} Promise resolving to the changelog page data
   * @throws {Error} If the API request fails
   */
  async changelog(): Promise<TPage> {
    return this.get("/api/instances/changelog/")
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the list of instance admins
   * @returns {Promise<IInstanceAdmin[]>} Promise resolving to an array of instance admins
   * @throws {Error} If the API request fails
   * @remarks This method uses the validateStatus: null option to bypass interceptors for unauthorized errors.
   */
  async admins(): Promise<IInstanceAdmin[]> {
    return this.get("/api/instances/admins/", { validateStatus: null })
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Updates the instance information
   * @param {Partial<IInstance>} data Data to update the instance with
   * @returns {Promise<IInstance>} Promise resolving to the updated instance information
   * @throws {Error} If the API request fails
   */
  async update(data: Partial<IInstance>): Promise<IInstance> {
    return this.patch("/api/instances/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Fetches the list of instance configurations
   * @returns {Promise<IInstanceConfiguration[]>} Promise resolving to an array of instance configurations
   * @throws {Error} If the API request fails
   */
  async configurations(): Promise<IInstanceConfiguration[]> {
    return this.get("/api/instances/configurations/")
      .then((response) => response.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Updates the instance configurations
   * @param {Partial<IFormattedInstanceConfiguration>} data Data to update the instance configurations with
   * @returns {Promise<IInstanceConfiguration[]>} The updated instance configurations
   * @throws {Error} If the API request fails
   */
  async updateConfigurations(data: Partial<IFormattedInstanceConfiguration>): Promise<IInstanceConfiguration[]> {
    return this.patch("/api/instances/configurations/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Sends a test email to the specified receiver to test SMTP configuration
   * @param {string} receiverEmail Email address to send the test email to
   * @returns {Promise<void>} Promise resolving to void
   * @throws {Error} If the API request fails
   */
  async sendTestEmail(receiverEmail: string): Promise<void> {
    return this.post("/api/instances/email-credentials-check/", {
      receiver_email: receiverEmail,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Disables the email configuration
   * @returns {Promise<void>} Promise resolving to void
   * @throws {Error} If the API request fails
   */
  async disableEmail(): Promise<void> {
    return this.delete("/api/instances/configurations/disable-email-feature/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Lists the installed plugins and whether this instance enabled them
   * @returns {Promise<TInstancePlugin[]>} Promise resolving to the plugins
   * @throws {Error} If the API request fails
   */
  async plugins(): Promise<TInstancePlugin[]> {
    return this.get("/api/instances/plugins/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Enables or disables a plugin for the instance (workspaces then enable and configure it)
   * @param {string} pluginId - The plugin id
   * @param {boolean} isEnabled - Whether workspaces can use it
   * @returns {Promise<TInstancePlugin>} Promise resolving to the updated plugin
   * @throws {Error} If the API request fails
   */
  async updatePlugin(pluginId: string, isEnabled: boolean): Promise<TInstancePluginDetail> {
    return this.patch(`/api/instances/plugins/${encodeURIComponent(pluginId)}/`, { is_enabled: isEnabled })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Retrieves a plugin with its instance options (secrets masked)
   * @param {string} pluginId - The plugin id
   * @returns {Promise<TInstancePluginDetail>} Promise resolving to the plugin
   * @throws {Error} If the API request fails
   */
  async plugin(pluginId: string): Promise<TInstancePluginDetail> {
    return this.get(`/api/instances/plugins/${encodeURIComponent(pluginId)}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Saves a plugin's instance options and/or whether it is enabled. A masked secret keeps the stored value.
   * @param {string} pluginId - The plugin id
   * @param {TInstancePluginUpdate} data - `is_enabled` and/or `settings` (partial: missing keys keep their value)
   * @returns {Promise<TInstancePluginDetail>} Promise resolving to the updated plugin
   * @throws {Error} If the API request fails ({ error, fields? })
   */
  async updatePluginSettings(pluginId: string, data: TInstancePluginUpdate): Promise<TInstancePluginDetail> {
    return this.patch(`/api/instances/plugins/${encodeURIComponent(pluginId)}/`, data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Lists every workspace and its use of a plugin (enabled, configured, last test, links, last sync, errors)
   * @param {string} pluginId - The plugin id
   * @returns {Promise<TInstancePluginWorkspace[]>} Promise resolving to the workspaces
   * @throws {Error} If the API request fails
   */
  async pluginWorkspaces(pluginId: string): Promise<TInstancePluginWorkspace[]> {
    return this.get(`/api/instances/plugins/${encodeURIComponent(pluginId)}/workspaces/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Retrieves the public details of the instance's GitHub App
   * @returns {Promise<TInstanceGithubApp>} Promise resolving to the app details
   * @throws {Error} If the API request fails
   */
  async githubApp(): Promise<TInstanceGithubApp> {
    return this.get("/api/instances/github-app/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Builds the GitHub App manifest and a one-time state for the registration form on github.com
   * @param {TInstanceGithubAppManifestRequest} data - Owner account and app name
   * @returns {Promise<TInstanceGithubAppManifestResponse>} Promise resolving to the manifest, state and form URL
   * @throws {Error} If the API request fails
   */
  async createGithubAppManifest(data: TInstanceGithubAppManifestRequest): Promise<TInstanceGithubAppManifestResponse> {
    return this.post("/api/instances/github-app/manifest/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Finishes the GitHub App registration with the code GitHub sent back
   * @param {{ code: string; state: string }} data - Temporary code and the state of the manifest request
   * @returns {Promise<TInstanceGithubApp>} Promise resolving to the app details
   * @throws {Error} If the API request fails
   */
  async completeGithubApp(data: { code: string; state: string }): Promise<TInstanceGithubApp> {
    return this.post("/api/instances/github-app/", data)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Disconnects the GitHub App from the instance (the app itself must be deleted on GitHub)
   * @returns {Promise<void>} Promise resolving to void
   * @throws {Error} If the API request fails
   */
  async disconnectGithubApp(): Promise<void> {
    return this.delete("/api/instances/github-app/")
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Uploads a branding image and makes it the slot's image: requests a presigned upload, sends the file straight
   * to the storage and confirms it.
   * @param {TInstanceBrandingSlot} slot - Image slot (favicon, logo_light, logo_dark, app_icon)
   * @param {File} file - The image
   * @returns {Promise<IInstanceBranding>} Promise resolving to the updated branding
   * @throws {Error} If a request fails (the API explains invalid types and sizes in `error`)
   */
  async uploadBrandingImage(slot: TInstanceBrandingSlot, file: File): Promise<IInstanceBranding> {
    // The type comes from the file's content; SVG is not detected that way, so fall back to the browser's guess
    // and let the API explain why SVG is refused.
    const { type } = await getFileMetaDataForUpload(file);
    const signedURLResponse: TFileSignedURLResponse = await this.post(`/api/instances/branding/${slot}/`, {
      name: file.name,
      size: file.size,
      type: type || file.type,
    })
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
    await new FileUploadService().uploadFile(
      signedURLResponse.upload_data.url,
      generateFileUploadPayload(signedURLResponse, file)
    );
    return this.patch(`/api/instances/branding/${slot}/${signedURLResponse.asset_id}/`, {})
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /**
   * Removes a branding image; the apps fall back to the Plane default
   * @param {TInstanceBrandingSlot} slot - Image slot
   * @returns {Promise<IInstanceBranding>} Promise resolving to the updated branding
   * @throws {Error} If the API request fails
   */
  async removeBrandingImage(slot: TInstanceBrandingSlot): Promise<IInstanceBranding> {
    return this.delete(`/api/instances/branding/${slot}/`)
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }
}
