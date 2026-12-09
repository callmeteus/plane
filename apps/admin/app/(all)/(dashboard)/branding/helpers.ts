/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IInstanceBranding, TInstanceBrandingSlot } from "@plane/types";

/** Same limit as the API. */
export const BRANDING_IMAGE_MAX_SIZE = 1024 * 1024;

export type TBrandingImageSlot = {
  slot: TInstanceBrandingSlot;
  urlKey: keyof Pick<IInstanceBranding, "favicon_url" | "logo_light_url" | "logo_dark_url" | "app_icon_url">;
  title: string;
  description: string;
  /** File types the API accepts for the slot (checked again on the server). */
  types: string[];
  accept: string;
  requirements: string;
  /** Square images only (icons). */
  square: boolean;
  /** Smallest width/height in pixels. */
  minSize: number;
  /** "icon" previews a small square; "logo" a wordmark. */
  kind: "icon" | "logo";
};

const PNG = "image/png";
const ICO = ["image/x-icon", "image/vnd.microsoft.icon"];
const LOGO_TYPES = [PNG, "image/jpeg", "image/jpg", "image/webp", "image/gif"];

export const BRANDING_IMAGE_SLOTS: TBrandingImageSlot[] = [
  {
    slot: "favicon",
    urlKey: "favicon_url",
    title: "Favicon",
    description: "The icon in browser tabs and bookmarks.",
    types: [PNG, ...ICO],
    accept: ".png,.ico,image/png,image/x-icon,image/vnd.microsoft.icon",
    requirements: "Square PNG or ICO, 32×32 px or larger.",
    square: true,
    minSize: 16,
    kind: "icon",
  },
  {
    slot: "app_icon",
    urlKey: "app_icon_url",
    title: "App icon",
    description: "Used when someone adds the app to a phone's home screen.",
    types: [PNG],
    accept: ".png,image/png",
    requirements: "Square PNG, 192×192 px or larger (512×512 px recommended).",
    square: true,
    minSize: 192,
    kind: "icon",
  },
  {
    slot: "logo_light",
    urlKey: "logo_light_url",
    title: "Logo for light backgrounds",
    description: "Shown on sign-in, onboarding and Plane Publish pages in light themes.",
    types: LOGO_TYPES,
    accept: ".png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif",
    requirements: "PNG, JPEG, WebP or GIF, about 40 px tall or more. If only one logo is set, it is used for both.",
    square: false,
    minSize: 16,
    kind: "logo",
  },
  {
    slot: "logo_dark",
    urlKey: "logo_dark_url",
    title: "Logo for dark backgrounds",
    description: "Shown on the same pages in dark themes.",
    types: LOGO_TYPES,
    accept: ".png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif",
    requirements: "PNG, JPEG, WebP or GIF, about 40 px tall or more. If only one logo is set, it is used for both.",
    square: false,
    minSize: 16,
    kind: "logo",
  },
];

const readImageSize = (file: File): Promise<{ width: number; height: number } | undefined> =>
  new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.addEventListener("load", () => {
      resolve({ width: image.naturalWidth, height: image.naturalHeight });
      URL.revokeObjectURL(url);
    });
    image.addEventListener("error", () => {
      resolve(undefined);
      URL.revokeObjectURL(url);
    });
    image.src = url;
  });

/**
 * Checks a picked file before uploading it. Returns the reason it cannot be used, or undefined when it is fine.
 * The API checks the type and size again.
 */
export const validateBrandingImage = async (
  definition: TBrandingImageSlot,
  file: File
): Promise<string | undefined> => {
  const isSvg = file.type === "image/svg+xml" || file.name.toLowerCase().endsWith(".svg");
  if (isSvg)
    return "SVG is not supported: the file storage serves SVG as a download, never as an image, because SVG files can run scripts.";
  if (file.type && !definition.types.includes(file.type)) return `Use a file of this type: ${definition.requirements}`;
  if (file.size > BRANDING_IMAGE_MAX_SIZE) return "The image is larger than 1 MB.";

  const size = await readImageSize(file);
  if (!size) return "This file could not be read as an image.";
  if (definition.square && size.width !== size.height)
    return `The image must be square; this one is ${size.width}×${size.height} px.`;
  if (Math.min(size.width, size.height) < definition.minSize)
    return `The image must be at least ${definition.minSize}×${definition.minSize} px; this one is ${size.width}×${size.height} px.`;
  return undefined;
};
