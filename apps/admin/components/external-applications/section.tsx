/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";

type Props = {
  title: string;
  description: ReactNode;
  children: ReactNode;
};

/** A titled part of an external application page, e.g. "Credentials" or "Features". */
export function ExternalApplicationSection(props: Props) {
  const { title, description, children } = props;
  return (
    <section className="flex flex-col gap-5">
      <div className="space-y-1 border-b border-subtle pb-3">
        <h3 className="text-h6-medium text-primary">{title}</h3>
        <p className="text-body-xs-regular text-tertiary">{description}</p>
      </div>
      {children}
    </section>
  );
}
