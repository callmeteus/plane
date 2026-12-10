/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useId } from "react";

/** The ClickUp mark (chevron + arc), inline so nothing is fetched from ClickUp. */
export function ClickUpLogo(props: { className?: string }) {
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
