/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getGoogleDriveFileUrl, getLinkEmbed } from "./link-embed";

describe("getLinkEmbed", () => {
  it("embeds Figma design, file and prototype links", () => {
    const url = "https://www.figma.com/design/AbC123/Checkout?node-id=1-2";
    expect(getLinkEmbed(url)).toEqual({
      provider: "figma",
      embedUrl: `https://www.figma.com/embed?embed_host=plane&url=${encodeURIComponent(url)}`,
    });
    expect(getLinkEmbed("https://figma.com/file/AbC123/Old")?.provider).toBe("figma");
    expect(getLinkEmbed("https://www.figma.com/proto/AbC123/Flow")?.provider).toBe("figma");
  });

  it("ignores Figma pages that are not files", () => {
    expect(getLinkEmbed("https://www.figma.com/files/recents")).toBeUndefined();
    expect(getLinkEmbed("https://www.figma.com/design")).toBeUndefined();
  });

  it("previews Google Drive files and folders", () => {
    expect(getLinkEmbed("https://drive.google.com/file/d/1aBc_D-e/view?usp=sharing")).toEqual({
      provider: "google-drive",
      embedUrl: "https://drive.google.com/file/d/1aBc_D-e/preview",
    });
    expect(getLinkEmbed("https://drive.google.com/open?id=1aBc")?.embedUrl).toBe(
      "https://drive.google.com/file/d/1aBc/preview"
    );
    expect(getLinkEmbed("https://drive.google.com/drive/u/0/folders/F0ld3r")?.embedUrl).toBe(
      "https://drive.google.com/embeddedfolderview?id=F0ld3r#list"
    );
    expect(getLinkEmbed("https://drive.google.com/drive/my-drive")).toBeUndefined();
  });

  it("previews Google Docs, Sheets and Slides", () => {
    expect(getLinkEmbed("https://docs.google.com/document/d/D0c/edit#heading=h.1")?.embedUrl).toBe(
      "https://docs.google.com/document/d/D0c/preview"
    );
    expect(getLinkEmbed("https://docs.google.com/spreadsheets/u/1/d/Sh33t/edit")?.embedUrl).toBe(
      "https://docs.google.com/spreadsheets/d/Sh33t/preview"
    );
    expect(getLinkEmbed("https://docs.google.com/presentation/d/Sl1des/edit")?.embedUrl).toBe(
      "https://docs.google.com/presentation/d/Sl1des/preview"
    );
  });

  it("previews every URL the Google Drive Picker returns", () => {
    const cases: Record<string, string> = {
      "https://docs.google.com/document/d/D0c/edit?usp=drive_web": "https://docs.google.com/document/d/D0c/preview",
      "https://docs.google.com/spreadsheets/d/Sh33t/edit?usp=drive_web#gid=0":
        "https://docs.google.com/spreadsheets/d/Sh33t/preview",
      "https://docs.google.com/presentation/d/Sl1des/edit?usp=drive_web":
        "https://docs.google.com/presentation/d/Sl1des/preview",
      "https://docs.google.com/forms/d/F0rm/edit?usp=drive_web":
        "https://docs.google.com/forms/d/F0rm/viewform?embedded=true",
      "https://drive.google.com/file/d/1aBc_D-e/view?usp=drive_web": "https://drive.google.com/file/d/1aBc_D-e/preview",
      "https://drive.google.com/drive/folders/F0ld3r?usp=drive_web":
        "https://drive.google.com/embeddedfolderview?id=F0ld3r#list",
    };
    for (const [url, embedUrl] of Object.entries(cases)) {
      expect(getLinkEmbed(url), url).toEqual({ provider: "google-drive", embedUrl });
    }
  });

  it("previews published forms, Workspace-domain and older Drive URLs", () => {
    expect(getLinkEmbed("https://docs.google.com/forms/d/e/1FAIpQ/viewform?usp=sf_link")?.embedUrl).toBe(
      "https://docs.google.com/forms/d/e/1FAIpQ/viewform?embedded=true"
    );
    expect(getLinkEmbed("https://docs.google.com/a/acme.com/document/d/D0c/edit")?.embedUrl).toBe(
      "https://docs.google.com/document/d/D0c/preview"
    );
    expect(getLinkEmbed("https://docs.google.com/file/d/F1le/edit")?.embedUrl).toBe(
      "https://drive.google.com/file/d/F1le/preview"
    );
    expect(getLinkEmbed("https://drive.google.com/file/u/1/d/F1le/view")?.embedUrl).toBe(
      "https://drive.google.com/file/d/F1le/preview"
    );
    expect(getLinkEmbed("https://drive.google.com/uc?id=F1le&export=download")?.embedUrl).toBe(
      "https://drive.google.com/file/d/F1le/preview"
    );
  });

  it("does not preview Google pages that are not a file", () => {
    expect(getLinkEmbed("https://docs.google.com/document/u/0/")).toBeUndefined();
    expect(getLinkEmbed("https://docs.google.com/document/d/e/2PACX/pub")).toBeUndefined();
    expect(getLinkEmbed("https://docs.google.com/forms/d/e")).toBeUndefined();
    expect(getLinkEmbed("https://drive.google.com/file/d")).toBeUndefined();
  });

  it("returns undefined for other or invalid links", () => {
    expect(getLinkEmbed("https://github.com/makeplane/plane")).toBeUndefined();
    expect(getLinkEmbed("https://evil.example/figma.com/design/x")).toBeUndefined();
    expect(getLinkEmbed("javascript:alert(1)")).toBeUndefined();
    expect(getLinkEmbed("not a url")).toBeUndefined();
  });
});

describe("getGoogleDriveFileUrl", () => {
  it("keeps the URL Google returned when it has a preview", () => {
    const url = "https://docs.google.com/document/d/D0c/edit?usp=drive_web";
    expect(getGoogleDriveFileUrl({ id: "D0c", url, mimeType: "application/vnd.google-apps.document" })).toBe(url);
  });

  it("falls back to the canonical Drive URL when the returned URL has no preview", () => {
    const fallback = getGoogleDriveFileUrl({
      id: "S1te",
      url: "https://sites.google.com/view/site",
      mimeType: "application/vnd.google-apps.site",
    });
    expect(fallback).toBe("https://drive.google.com/file/d/S1te/view");
    expect(getLinkEmbed(fallback)?.provider).toBe("google-drive");
    expect(getGoogleDriveFileUrl({ id: "F1le" })).toBe("https://drive.google.com/file/d/F1le/view");
  });

  it("uses the folder URL for folders", () => {
    const url = getGoogleDriveFileUrl({ id: "F0ld3r", mimeType: "application/vnd.google-apps.folder" });
    expect(url).toBe("https://drive.google.com/drive/folders/F0ld3r");
    expect(getLinkEmbed(url)?.embedUrl).toBe("https://drive.google.com/embeddedfolderview?id=F0ld3r#list");
  });

  it("keeps a returned URL when there is no id to build one from", () => {
    expect(getGoogleDriveFileUrl({ id: "", url: "https://example.com/file" })).toBe("https://example.com/file");
  });
});
