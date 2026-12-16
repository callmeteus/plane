/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ChangeHandlerPayload, CustomLogoImageConfig, LogoImageValue } from "@plane/blocks/emoji-icon-picker";
import { RANDOM_EMOJI_CODES } from "@plane/constants";
import { EFileAssetType } from "@plane/types";
import type { TLogoProps } from "@plane/types";
import { FileService } from "@/services/file.service";

const fileService = new FileService();

/**
 * Uploads an image to use as a project logo. With a `projectId` the image is bound to that project
 * (the API requires a project admin); without one (the create modal) it stays unbound until the
 * project that uses it is created.
 */
export const uploadProjectLogoImage = async (
  workspaceSlug: string,
  projectId: string | undefined,
  file: File
): Promise<LogoImageValue> => {
  const response = await fileService.uploadWorkspaceAsset(
    workspaceSlug,
    { entity_identifier: projectId ?? "", entity_type: EFileAssetType.PROJECT_LOGO },
    file
  );
  return { asset_id: response.asset_id, url: response.asset_url };
};

/** The logo a project falls back to when its custom image is removed. */
export const getDefaultProjectLogo = (): TLogoProps => ({
  in_use: "emoji",
  emoji: { value: RANDOM_EMOJI_CODES[Math.floor(Math.random() * RANDOM_EMOJI_CODES.length)] },
});

/** Turns a picker selection into project `logo_props`. */
export const getProjectLogoFromPicker = (value: ChangeHandlerPayload): TLogoProps => {
  if (value.type === "emoji") return { in_use: "emoji", emoji: { value: value.value } };
  if (value.type === "icon") return { in_use: "icon", icon: value.value };
  return { in_use: "image", image: value.value };
};

/** The tab the picker opens on for the current logo. */
export const getProjectLogoPickerTab = (logo: TLogoProps | undefined): "emoji" | "icon" | "image" => {
  if (logo?.in_use === "emoji") return "emoji";
  if (logo?.in_use === "image") return "image";
  return "icon";
};

/** The "Custom" tab of the project logo picker. */
export const getProjectLogoImageConfig = (params: {
  workspaceSlug: string;
  projectId?: string;
  logo: TLogoProps | undefined;
  onRemove: () => void;
}): CustomLogoImageConfig => ({
  value: params.logo?.in_use === "image" ? params.logo.image : null,
  onUpload: (file) => uploadProjectLogoImage(params.workspaceSlug, params.projectId, file),
  onRemove: params.onRemove,
});
