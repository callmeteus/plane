/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export type TLinkEmbedProvider = "figma" | "google-drive";

export type TLinkEmbed = {
  provider: TLinkEmbedProvider;
  /** URL to load in an iframe to preview the linked file. */
  embedUrl: string;
};

const FIGMA_HOSTS = new Set(["figma.com", "www.figma.com"]);
const FIGMA_PATHS = new Set(["file", "design", "proto", "board", "slides", "deck"]);
const GOOGLE_DOC_TYPES = new Set(["document", "spreadsheets", "presentation", "forms", "drawings"]);

const parseUrl = (url: string): URL | undefined => {
  try {
    return new URL(url.trim());
  } catch {
    return undefined;
  }
};

/**
 * Embeddable preview for links to Figma files and Google Drive / Docs files, like Jira's smart links.
 * Returns `undefined` for any other link.
 */
export const getLinkEmbed = (url: string): TLinkEmbed | undefined => {
  const parsed = parseUrl(url);
  if (!parsed || !["http:", "https:"].includes(parsed.protocol)) return undefined;

  const host = parsed.hostname.toLowerCase();
  const segments = parsed.pathname.split("/").filter(Boolean);

  if (FIGMA_HOSTS.has(host) && FIGMA_PATHS.has(segments[0] ?? "") && segments[1]) {
    return {
      provider: "figma",
      embedUrl: `https://www.figma.com/embed?embed_host=plane&url=${encodeURIComponent(parsed.toString())}`,
    };
  }

  if (host === "drive.google.com") {
    // drive.google.com/file/d/<id>/view
    if (segments[0] === "file" && segments[1] === "d" && segments[2])
      return { provider: "google-drive", embedUrl: `https://drive.google.com/file/d/${segments[2]}/preview` };
    // drive.google.com/drive/folders/<id> (also under /drive/u/<n>/folders/<id>)
    const folderIndex = segments.indexOf("folders");
    if (segments[0] === "drive" && folderIndex !== -1 && segments[folderIndex + 1])
      return {
        provider: "google-drive",
        embedUrl: `https://drive.google.com/embeddedfolderview?id=${segments[folderIndex + 1]}#list`,
      };
    // drive.google.com/open?id=<id>
    const openId = parsed.searchParams.get("id");
    if (segments[0] === "open" && openId)
      return { provider: "google-drive", embedUrl: `https://drive.google.com/file/d/${openId}/preview` };
    return undefined;
  }

  // docs.google.com/<type>/d/<id>/edit (also under /<type>/u/<n>/d/<id>)
  if (host === "docs.google.com" && GOOGLE_DOC_TYPES.has(segments[0] ?? "")) {
    const idIndex = segments.indexOf("d");
    const id = idIndex !== -1 ? segments[idIndex + 1] : undefined;
    if (id && id !== "e")
      return { provider: "google-drive", embedUrl: `https://docs.google.com/${segments[0]}/d/${id}/preview` };
  }

  return undefined;
};
