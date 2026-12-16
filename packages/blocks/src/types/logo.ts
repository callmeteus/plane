/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type Logo = {
  in_use: "emoji" | "icon" | "image";
  emoji?: {
    value?: string;
    url?: string;
  };
  icon?: {
    name?: string;
    color?: string;
    background_color?: string;
  };
  /** An uploaded image (project logos only); `url` is the asset's static path, built by the API */
  image?: {
    asset_id?: string;
    url?: string;
  };
};

/** @deprecated Use Logo instead. */
export type TLogoProps = Logo;
