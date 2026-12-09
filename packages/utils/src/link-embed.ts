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
const GOOGLE_DOC_TYPES = new Set(["document", "spreadsheets", "presentation", "drawings"]);
const GOOGLE_DRIVE_FOLDER_MIME_TYPE = "application/vnd.google-apps.folder";

const parseUrl = (url: string): URL | undefined => {
  try {
    return new URL(url.trim());
  } catch {
    return undefined;
  }
};

/** Google Workspace accounts may prefix paths with `/a/<domain>/` (e.g. docs.google.com/a/acme.com/document/d/<id>). */
const withoutWorkspaceDomain = (segments: string[]): string[] =>
  segments[0] === "a" && segments.length > 2 ? segments.slice(2) : segments;

/** The id after a `d` segment, as in `/file/d/<id>` or `/document/u/1/d/<id>`. */
const idAfterD = (segments: string[]): string | undefined => {
  const index = segments.indexOf("d");
  return index === -1 ? undefined : segments[index + 1];
};

const drivePreviewUrl = (id: string) => `https://drive.google.com/file/d/${encodeURIComponent(id)}/preview`;

const getGoogleDriveEmbedUrl = (host: string, segments: string[], params: URLSearchParams): string | undefined => {
  if (host === "drive.google.com") {
    // drive.google.com/file/d/<id>/view (also /file/u/<n>/d/<id>)
    if (segments[0] === "file") {
      const id = idAfterD(segments);
      return id ? drivePreviewUrl(id) : undefined;
    }
    // drive.google.com/drive/folders/<id> (also under /drive/u/<n>/folders/<id>)
    const folderIndex = segments.indexOf("folders");
    if (segments[0] === "drive" && folderIndex !== -1 && segments[folderIndex + 1])
      return `https://drive.google.com/embeddedfolderview?id=${encodeURIComponent(segments[folderIndex + 1])}#list`;
    // drive.google.com/open?id=<id>, drive.google.com/uc?id=<id>
    const queryId = params.get("id");
    if ((segments[0] === "open" || segments[0] === "uc") && queryId) return drivePreviewUrl(queryId);
    return undefined;
  }

  // docs.google.com/file/d/<id>/edit: an uploaded file opened from the old Docs list
  if (segments[0] === "file") {
    const id = idAfterD(segments);
    return id ? drivePreviewUrl(id) : undefined;
  }

  // docs.google.com/forms/d/<id>/edit and published forms at docs.google.com/forms/d/e/<id>/viewform
  if (segments[0] === "forms") {
    const id = idAfterD(segments);
    if (!id) return undefined;
    if (id === "e") {
      const publishedId = segments[segments.indexOf("d") + 2];
      return publishedId
        ? `https://docs.google.com/forms/d/e/${encodeURIComponent(publishedId)}/viewform?embedded=true`
        : undefined;
    }
    return `https://docs.google.com/forms/d/${encodeURIComponent(id)}/viewform?embedded=true`;
  }

  // docs.google.com/<type>/d/<id>/edit (also under /<type>/u/<n>/d/<id>); `/d/e/<id>` is a published copy
  if (GOOGLE_DOC_TYPES.has(segments[0] ?? "")) {
    const id = idAfterD(segments);
    if (id && id !== "e") return `https://docs.google.com/${segments[0]}/d/${encodeURIComponent(id)}/preview`;
  }

  return undefined;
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

  if (host === "drive.google.com" || host === "docs.google.com") {
    const googleEmbed = getGoogleDriveEmbedUrl(host, withoutWorkspaceDomain(segments), parsed.searchParams);
    if (googleEmbed) return { provider: "google-drive", embedUrl: googleEmbed };
  }

  return undefined;
};

export type TGoogleDriveFileRef = {
  id: string;
  /** The URL Google returned for the file, if any. */
  url?: string;
  mimeType?: string;
};

/**
 * The URL to save for a file picked from Google Drive: the URL Google returned when it has a preview, otherwise the
 * file's (or folder's) canonical Drive URL, which always opens the file and previews in the links list.
 */
export const getGoogleDriveFileUrl = (file: TGoogleDriveFileRef): string => {
  if (file.url && getLinkEmbed(file.url)?.provider === "google-drive") return file.url;
  if (!file.id) return file.url ?? "";
  const id = encodeURIComponent(file.id);
  if (file.mimeType === GOOGLE_DRIVE_FOLDER_MIME_TYPE) return `https://drive.google.com/drive/folders/${id}`;
  return `https://drive.google.com/file/d/${id}/view`;
};
