/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { describe, expect, it } from "vitest";
import { getLinkEmbed } from "./link-embed";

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

  it("returns undefined for other or invalid links", () => {
    expect(getLinkEmbed("https://github.com/makeplane/plane")).toBeUndefined();
    expect(getLinkEmbed("https://evil.example/figma.com/design/x")).toBeUndefined();
    expect(getLinkEmbed("javascript:alert(1)")).toBeUndefined();
    expect(getLinkEmbed("not a url")).toBeUndefined();
  });
});
