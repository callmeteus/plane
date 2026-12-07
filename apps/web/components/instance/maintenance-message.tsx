/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";

export function MaintenanceMessage() {
  // plane hooks
  const { t } = useTranslation();
  const linkMap = [
    {
      key: "mail_to",
      label: t("common_empty_state.error_page.contact_support"),
      value: "mailto:support@plane.so",
    },
  ];

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h1 className="text-left text-h5-semibold text-primary">&#x1F6A7; {t("instance.maintenance.title")}</h1>
        <span className="text-left text-body-sm-medium text-secondary">{t("instance.maintenance.description")}</span>
      </div>
      <div className="mt-1 flex items-center justify-start gap-6">
        {linkMap.map((link) => (
          <div key={link.key}>
            <a
              href={link.value}
              target="_blank"
              rel="noopener noreferrer"
              className="text-body-xs-regular text-accent-primary hover:underline"
            >
              {link.label}
            </a>
          </div>
        ))}
      </div>
    </>
  );
}
