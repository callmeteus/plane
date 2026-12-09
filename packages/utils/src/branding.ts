/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { IInstanceBranding } from "@plane/types";
// local imports
import { getFileURL } from "./file";

/** Product name used when the instance has no branding of its own. */
export const DEFAULT_BRAND_NAME = "Plane";

/** localStorage key where the head script keeps the last branding seen, to brand the next page load right away. */
export const BRANDING_STORAGE_KEY = "plane_branding";

export type TResolvedBranding = {
  /** Product name ("Plane" unless set in God Mode). */
  name: string;
  tagline: string;
  /** True when the instance uses a name of its own instead of "Plane". */
  isCustomName: boolean;
  faviconUrl: string | undefined;
  logoLightUrl: string | undefined;
  logoDarkUrl: string | undefined;
  appIconUrl: string | undefined;
};

/** What the head script needs: name and tagline for titles, absolute URLs for the icons. */
export type TBrandingHeadData = {
  name: string;
  tagline: string;
  favicon_url: string | null;
  app_icon_url: string | null;
};

export type TBrandingHead = {
  /** Re-brands the document now and on every later title/icon change, and caches the branding for the next load. */
  apply: (branding: TBrandingHeadData) => void;
};

const toURL = (path: string | null | undefined): string | undefined => (path ? getFileURL(path) : undefined);

/**
 * Branding with defaults applied and image paths turned into absolute URLs.
 * @param branding - `config.branding` from the instance endpoint (missing while it loads)
 */
export const resolveBranding = (branding?: IInstanceBranding | null): TResolvedBranding => {
  const name = branding?.name?.trim() || DEFAULT_BRAND_NAME;
  return {
    name,
    tagline: branding?.tagline?.trim() ?? "",
    isCustomName: name !== DEFAULT_BRAND_NAME,
    faviconUrl: toURL(branding?.favicon_url),
    logoLightUrl: toURL(branding?.logo_light_url),
    logoDarkUrl: toURL(branding?.logo_dark_url),
    appIconUrl: toURL(branding?.app_icon_url),
  };
};

/**
 * Logo for the current theme. A dark theme uses the logo for dark backgrounds; when only one logo is set it is used
 * for both. Undefined means "show the Plane logo".
 * @param branding - resolved branding
 * @param theme - resolved theme name from next-themes ("light", "dark", "dark-contrast", ...)
 */
export const getBrandLogoUrl = (branding: TResolvedBranding, theme: string | undefined): string | undefined => {
  const isDark = !!theme && theme.startsWith("dark");
  return isDark ? (branding.logoDarkUrl ?? branding.logoLightUrl) : (branding.logoLightUrl ?? branding.logoDarkUrl);
};

/** Head-script payload for a resolved branding. */
export const getBrandingHeadData = (branding: TResolvedBranding): TBrandingHeadData => ({
  name: branding.name,
  tagline: branding.tagline,
  favicon_url: branding.faviconUrl ?? null,
  app_icon_url: branding.appIconUrl ?? null,
});

/**
 * Document title with the product name replaced by the brand: the apps' default titles become "<name>" (or
 * "<name> | <tagline>") and titles ending in "- Plane" / "| Plane" end in the brand name instead. Other titles are
 * returned as they are, so applying it twice changes nothing.
 *
 * Must stay self-contained (no imports, no outer variables): its source is inlined into the head script.
 */
export function getBrandedTitle(title: string, branding: { name?: string; tagline?: string } | null): string {
  if (!branding) return title;
  const name = (branding.name || "").trim() || "Plane";
  const tagline = (branding.tagline || "").trim();
  const defaultTitles = [
    "Plane",
    "Plane | Simple, extensible, open-source project management tool.",
    "Plane Publish | Make your Plane boards public with one-click",
  ];
  if (defaultTitles.indexOf(title) !== -1) return tagline ? name + " | " + tagline : name;
  const match = /^(.+) ([-|]) Plane(?: Web)?$/.exec(title);
  if (match) return match[1] + " " + match[2] + " " + name;
  return title;
}

/**
 * Installs (once per page) the branding of the document head: title, favicon and apple-touch-icon links and the
 * application-name metas. It watches the head, so titles set later by route meta, React or `document.title` are
 * branded as soon as they change. The last branding applied is cached in localStorage and used at once on the next
 * load, before the instance config arrives.
 *
 * Must stay self-contained (no imports, no outer variables): its source runs as an inline script in the document head.
 * @param brandTitle - `getBrandedTitle`, passed in so the inline script carries one implementation
 */
export function installBrandingHead(brandTitle: typeof getBrandedTitle): TBrandingHead {
  const holder = window as unknown as { __PLANE_BRANDING__?: TBrandingHead };
  if (holder.__PLANE_BRANDING__) return holder.__PLANE_BRANDING__;

  const storageKey = "plane_branding";
  let branding: TBrandingHeadData | null = null;
  try {
    branding = JSON.parse(window.localStorage.getItem(storageKey) || "null") as TBrandingHeadData | null;
  } catch {
    branding = null;
  }

  // oxlint-disable-next-line unicorn/consistent-function-scoping -- stays inside: this function's source is inlined
  const setIcon = (link: HTMLLinkElement, href: string | null) => {
    // Remember the app's own icon so removing the brand icon restores it
    if (!link.hasAttribute("data-default-href")) {
      link.setAttribute("data-default-href", link.getAttribute("href") || "");
      link.setAttribute("data-default-type", link.getAttribute("type") || "");
    }
    const nextHref = href || link.getAttribute("data-default-href") || "";
    // The default links declare image/png; an uploaded favicon may be an ICO
    const nextType = href ? "" : link.getAttribute("data-default-type") || "";
    if (link.getAttribute("href") !== nextHref) link.setAttribute("href", nextHref);
    if ((link.getAttribute("type") || "") !== nextType) {
      if (nextType) link.setAttribute("type", nextType);
      else link.removeAttribute("type");
    }
  };

  // The title before branding, so a new name or tagline re-brands it instead of the already branded one
  let sourceTitle = "";
  let brandedTitle = "";

  const update = () => {
    const current = branding;
    if (!current) return;
    const raw = brandedTitle && document.title === brandedTitle ? sourceTitle : document.title;
    const title = brandTitle(raw, current);
    sourceTitle = raw;
    brandedTitle = title;
    if (title !== document.title) document.title = title;
    document.querySelectorAll<HTMLLinkElement>('link[rel~="icon"]').forEach((link) => {
      setIcon(link, current.favicon_url);
    });
    document.querySelectorAll<HTMLLinkElement>('link[rel="apple-touch-icon"]').forEach((link) => {
      setIcon(link, current.app_icon_url);
    });
    document
      .querySelectorAll<HTMLMetaElement>('meta[name="application-name"], meta[name="apple-mobile-web-app-title"]')
      .forEach((meta) => {
        if (meta.getAttribute("content") !== current.name) meta.setAttribute("content", current.name);
      });
  };

  const api: TBrandingHead = {
    apply: (next) => {
      branding = next;
      try {
        window.localStorage.setItem(storageKey, JSON.stringify(next));
      } catch {
        // storage can be unavailable (private mode); the branding still applies to this page
      }
      update();
    },
  };
  holder.__PLANE_BRANDING__ = api;

  update();
  if (typeof MutationObserver !== "undefined" && document.head) {
    new MutationObserver(update).observe(document.head, { childList: true, subtree: true, characterData: true });
  }
  return api;
}

/**
 * Inline script for the document head (after the title and icon links): brands the page from the cached branding
 * before the app loads, so a returning visitor does not see the "Plane" title or icon first.
 */
export const BRANDING_HEAD_SCRIPT = `(${installBrandingHead.toString()})(${getBrandedTitle.toString()});`;
