/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// Due to some weird issue with the import order, the import of useFontFaceObserver
// should be after the imported here rather than some below helper functions as it is in the original file

import useFontFaceObserver from "use-font-face-observer";
import { useState } from "react";
import { ProjectsOutline } from "@makeplane/propel/icons";
import { getFileURL } from "@plane/utils";
// types
import type { Logo as LogoType } from "../types/logo";
// local imports
import { getEmojiSize, stringToEmoji } from "./helper";
import { LUCIDE_ICONS_LIST } from "./lucide-icons";

export type LogoProps = {
  logo?: LogoType;
  size?: number;
  type?: "lucide" | "material";
  /** Shown when a custom image logo fails to load. Defaults to the project icon. */
  imageFallback?: React.ReactNode;
};

type LogoImageProps = {
  url: string;
  size: number;
  fallback?: React.ReactNode;
};

/** A custom (uploaded) logo image, sized like the emoji and icon logos. */
function LogoImage({ url, size, fallback }: LogoImageProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const src = getFileURL(url) ?? url;

  if (failedSrc === src)
    return fallback ?? <ProjectsOutline className="shrink-0 text-secondary" style={{ height: size, width: size }} />;

  return (
    <img
      src={src}
      alt=""
      className="shrink-0 rounded-sm object-cover"
      style={{ height: size, width: size }}
      onError={() => setFailedSrc(src)}
      draggable={false}
      loading="lazy"
    />
  );
}

export function Logo({ logo, size = 16, type = "material", imageFallback }: LogoProps) {
  const isMaterialSymbolsFontLoaded = useFontFaceObserver([
    {
      family: "Material Symbols Rounded",
      style: "normal",
      weight: "normal",
      stretch: "condensed",
    },
  ]);

  // Reusable loading skeleton
  const loadingSkeleton = <span style={{ height: size, width: size }} className="rounded-sm bg-layer-1" />;

  // Early returns for loading/empty states
  if (!logo || !logo.in_use) return loadingSkeleton;

  const { in_use, emoji, icon, image } = logo;

  // Custom image rendering
  if (in_use === "image") {
    if (!image?.url) return loadingSkeleton;
    return <LogoImage key={image.url} url={image.url} size={size} fallback={imageFallback} />;
  }

  const value = in_use === "emoji" ? emoji?.value : icon?.name;

  if (!value) return loadingSkeleton;

  // Emoji rendering
  if (in_use === "emoji") {
    return (
      <span
        className="flex items-center justify-center"
        style={{
          fontSize: `${getEmojiSize(size)}rem`,
          lineHeight: `${getEmojiSize(size)}rem`,
          height: size,
          width: size,
        }}
      >
        {stringToEmoji(emoji?.value || "")}
      </span>
    );
  }

  // Icon rendering
  if (in_use === "icon") {
    const color = icon?.color;

    // Lucide icon
    if (type === "lucide") {
      const lucideIcon = LUCIDE_ICONS_LIST.find((item) => item.name === value);
      if (!lucideIcon) return null;

      const LucideIconElement = lucideIcon.element;
      return <LucideIconElement style={{ color, height: size, width: size }} />;
    }

    if (!isMaterialSymbolsFontLoaded) return loadingSkeleton;

    // Material icon
    return (
      <span
        className="material-symbols-rounded"
        style={{
          fontSize: size,
          color,
          scale: "115%",
        }}
      >
        {value}
      </span>
    );
  }

  return null;
}
