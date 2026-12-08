/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
import { setDateLocale } from "@plane/utils";

type Props = {
  children: React.ReactNode;
};

/**
 * Keeps the date helpers of @plane/utils in the interface language. It runs during render (it is
 * idempotent) so the first paint already shows dates in that language; a language change re-renders
 * this wrapper, and every component that translates text, with the new locale in place.
 */
export function DateLocaleWrapper({ children }: Props) {
  const { currentLocale } = useTranslation();
  setDateLocale(currentLocale);
  return <>{children}</>;
}
