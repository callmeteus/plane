/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  BRANDING_HEAD_SCRIPT,
  BRANDING_STORAGE_KEY,
  getBrandLogoUrl,
  getBrandedTitle,
  installBrandingHead,
  resolveBranding,
} from "./branding";
import type { TBrandingHead, TBrandingHeadData } from "./branding";

const PLANE_TITLE = "Plane | Simple, extensible, open-source project management tool.";
const E7 = { name: "E7 Desk", tagline: "" };

describe("getBrandedTitle", () => {
  it("turns the default titles into the brand name", () => {
    expect(getBrandedTitle(PLANE_TITLE, E7)).toBe("E7 Desk");
    expect(getBrandedTitle("Plane Publish | Make your Plane boards public with one-click", E7)).toBe("E7 Desk");
    expect(getBrandedTitle("Plane", E7)).toBe("E7 Desk");
  });

  it("adds the tagline to the default title only", () => {
    const branding = { name: "E7 Desk", tagline: "Work, tracked" };
    expect(getBrandedTitle(PLANE_TITLE, branding)).toBe("E7 Desk | Work, tracked");
    expect(getBrandedTitle("Sign up - Plane", branding)).toBe("Sign up - E7 Desk");
  });

  it("replaces a trailing product name", () => {
    expect(getBrandedTitle("Forgot Password - Plane", E7)).toBe("Forgot Password - E7 Desk");
    expect(getBrandedTitle("Settings | Plane", E7)).toBe("Settings | E7 Desk");
    expect(getBrandedTitle("Authentication Settings - Plane Web", E7)).toBe("Authentication Settings - E7 Desk");
  });

  it("leaves other titles alone and is idempotent", () => {
    expect(getBrandedTitle("Acme - Projects", E7)).toBe("Acme - Projects");
    expect(getBrandedTitle("Plane AI - Chat", E7)).toBe("Plane AI - Chat");
    expect(getBrandedTitle("General Settings - God Mode", E7)).toBe("General Settings - God Mode");
    const once = getBrandedTitle("Sign up - Plane", E7);
    expect(getBrandedTitle(once, E7)).toBe(once);
    expect(getBrandedTitle(getBrandedTitle(PLANE_TITLE, E7), E7)).toBe("E7 Desk");
  });

  it("keeps a name with replacement patterns literal", () => {
    expect(getBrandedTitle("Sign up - Plane", { name: "$& Co" })).toBe("Sign up - $& Co");
  });

  it("uses Plane when there is no name, and changes nothing without branding", () => {
    expect(getBrandedTitle(PLANE_TITLE, { name: "  ", tagline: "" })).toBe("Plane");
    expect(getBrandedTitle(PLANE_TITLE, null)).toBe(PLANE_TITLE);
  });
});

describe("resolveBranding", () => {
  it("defaults to Plane without branding", () => {
    expect(resolveBranding(undefined)).toEqual({
      name: "Plane",
      tagline: "",
      isCustomName: false,
      faviconUrl: undefined,
      logoLightUrl: undefined,
      logoDarkUrl: undefined,
      appIconUrl: undefined,
    });
  });

  it("flags a custom name and keeps absolute URLs", () => {
    const branding = resolveBranding({
      name: "E7 Desk",
      tagline: " Work ",
      favicon_url: "https://cdn.example/favicon.png",
      logo_light_url: null,
      logo_dark_url: "https://cdn.example/dark.png",
      app_icon_url: null,
    });
    expect(branding.name).toBe("E7 Desk");
    expect(branding.tagline).toBe("Work");
    expect(branding.isCustomName).toBe(true);
    expect(branding.faviconUrl).toBe("https://cdn.example/favicon.png");
    expect(branding.logoLightUrl).toBeUndefined();
  });

  it("picks the logo for the theme and falls back to the other variant", () => {
    const both = { ...resolveBranding(undefined), logoLightUrl: "light", logoDarkUrl: "dark" };
    expect(getBrandLogoUrl(both, "light")).toBe("light");
    expect(getBrandLogoUrl(both, "dark")).toBe("dark");
    expect(getBrandLogoUrl(both, "dark-contrast")).toBe("dark");
    expect(getBrandLogoUrl(both, undefined)).toBe("light");
    expect(getBrandLogoUrl({ ...both, logoLightUrl: undefined }, "light")).toBe("dark");
    expect(getBrandLogoUrl({ ...both, logoDarkUrl: undefined }, "dark")).toBe("light");
    expect(getBrandLogoUrl(resolveBranding(undefined), "dark")).toBeUndefined();
  });
});

// Minimal DOM for the head script: elements with attributes, a title and localStorage
class FakeElement {
  attributes = new Map<string, string>();
  constructor(attributes: Record<string, string>) {
    Object.entries(attributes).forEach(([key, value]) => this.attributes.set(key, value));
  }
  getAttribute(name: string) {
    return this.attributes.get(name) ?? null;
  }
  setAttribute(name: string, value: string) {
    this.attributes.set(name, value);
  }
  hasAttribute(name: string) {
    return this.attributes.has(name);
  }
  removeAttribute(name: string) {
    this.attributes.delete(name);
  }
}

const createDocument = (title: string) => {
  const icon = new FakeElement({ rel: "icon", type: "image/png", href: "/favicon-32x32.png" });
  const shortcut = new FakeElement({ rel: "shortcut icon", href: "/favicon.ico" });
  const touch = new FakeElement({ rel: "apple-touch-icon", href: "/icon-180.png" });
  const appName = new FakeElement({ name: "application-name", content: "Plane" });
  const document = {
    title,
    head: {},
    querySelectorAll: (selector: string) => {
      if (selector === 'link[rel~="icon"]') return [icon, shortcut];
      if (selector === 'link[rel="apple-touch-icon"]') return [touch];
      if (selector.startsWith("meta")) return [appName];
      return [];
    },
  };
  return { document, icon, shortcut, touch, appName };
};

const createStorage = (initial: Record<string, string> = {}) => {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
    values,
  };
};

const BRANDING: TBrandingHeadData = {
  name: "E7 Desk",
  tagline: "",
  favicon_url: "https://desk.example/api/assets/v2/static/1/",
  app_icon_url: null,
};

describe("installBrandingHead", () => {
  let dom: ReturnType<typeof createDocument>;
  let storage: ReturnType<typeof createStorage>;

  const install = (cached?: TBrandingHeadData) => {
    dom = createDocument(PLANE_TITLE);
    storage = createStorage(cached ? { [BRANDING_STORAGE_KEY]: JSON.stringify(cached) } : {});
    vi.stubGlobal("document", dom.document);
    vi.stubGlobal("window", { localStorage: storage });
  };

  beforeEach(() => install());
  afterEach(() => vi.unstubAllGlobals());

  it("changes nothing until branding is known", () => {
    installBrandingHead(getBrandedTitle);

    expect(dom.document.title).toBe(PLANE_TITLE);
    expect(dom.icon.getAttribute("href")).toBe("/favicon-32x32.png");
  });

  it("applies branding to the title, icons and metas, and caches it", () => {
    installBrandingHead(getBrandedTitle).apply(BRANDING);

    expect(dom.document.title).toBe("E7 Desk");
    expect(dom.icon.getAttribute("href")).toBe(BRANDING.favicon_url);
    expect(dom.icon.hasAttribute("type")).toBe(false);
    expect(dom.shortcut.getAttribute("href")).toBe(BRANDING.favicon_url);
    // No app icon: the default stays
    expect(dom.touch.getAttribute("href")).toBe("/icon-180.png");
    expect(dom.appName.getAttribute("content")).toBe("E7 Desk");
    expect(JSON.parse(storage.values.get(BRANDING_STORAGE_KEY) ?? "null")).toEqual(BRANDING);
  });

  it("restores the default icons when the brand icon is removed", () => {
    const head = installBrandingHead(getBrandedTitle);
    head.apply(BRANDING);
    head.apply({ ...BRANDING, favicon_url: null });

    expect(dom.icon.getAttribute("href")).toBe("/favicon-32x32.png");
    expect(dom.icon.getAttribute("type")).toBe("image/png");
  });

  it("installs once per page", () => {
    const first = installBrandingHead(getBrandedTitle);
    expect(installBrandingHead(getBrandedTitle)).toBe(first);
  });

  it("runs as an inline script and brands the page from the cache", () => {
    install(BRANDING);
    // oxlint-disable-next-line no-new-func -- this is how the browser runs the inline script
    new Function(BRANDING_HEAD_SCRIPT)();

    expect(dom.document.title).toBe("E7 Desk");
    expect(dom.icon.getAttribute("href")).toBe(BRANDING.favicon_url);
    const head = (globalThis.window as unknown as { __PLANE_BRANDING__?: TBrandingHead }).__PLANE_BRANDING__;
    // The instance config arrives with a newer branding: the title is re-branded from the original one
    head?.apply({ ...BRANDING, name: "E7", tagline: "Work" });
    expect(dom.document.title).toBe("E7 | Work");
    dom.document.title = "Sign up - Plane";
    head?.apply({ ...BRANDING, name: "E7", tagline: "Work" });
    expect(dom.document.title).toBe("Sign up - E7");
  });
});
