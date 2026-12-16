/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";

// Copies of the web app's plugin logos (apps/web/plugins/<id>/logo.tsx): inline SVGs, nothing is fetched.

type TLogoProps = { className?: string };

/** The Jira mark. */
export function JiraLogo(props: TLogoProps) {
  const { className } = props;
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
      <path
        fill="#2684FF"
        d="M11.571 11.513H0a5.218 5.218 0 0 0 5.232 5.215h2.13v2.057A5.215 5.215 0 0 0 12.575 24V12.518a1.005 1.005 0 0 0-1.005-1.005zm5.723-5.756H5.736a5.215 5.215 0 0 0 5.215 5.214h2.129v2.058a5.218 5.218 0 0 0 5.215 5.214V6.758a1.001 1.001 0 0 0-1.001-1.001zM23.013 0H11.455a5.215 5.215 0 0 0 5.215 5.215h2.129v2.057A5.215 5.215 0 0 0 24 12.483V1.005A1.001 1.001 0 0 0 23.013 0z"
      />
    </svg>
  );
}

/** The ClickUp mark (chevron + arc). */
export function ClickUpLogo(props: TLogoProps) {
  const { className } = props;
  // unique gradient ids per instance (several icons can be on the same page)
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const top = `clickup-top-${id}`;
  const bottom = `clickup-bottom-${id}`;
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <defs>
        <linearGradient id={top} x1="4.5" y1="13.8" x2="19.5" y2="4.8" gradientUnits="userSpaceOnUse">
          <stop stopColor="#8930FD" />
          <stop offset="1" stopColor="#49CCF9" />
        </linearGradient>
        <linearGradient id={bottom} x1="3.6" y1="18" x2="20.4" y2="18" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FF02F0" />
          <stop offset="1" stopColor="#FFC800" />
        </linearGradient>
      </defs>
      <path d="M4.5 11.2 12 4.8l7.5 6.4-2.2 2.6L12 9.3l-5.3 4.5-2.2-2.6Z" fill={`url(#${top})`} />
      <path
        d="m3.6 16.6 2.7-2.1c1.5 1.9 3.4 2.9 5.7 2.9s4.2-1 5.7-2.9l2.7 2.1C18.2 19.4 15.4 21 12 21s-6.2-1.6-8.4-4.4Z"
        fill={`url(#${bottom})`}
      />
    </svg>
  );
}
