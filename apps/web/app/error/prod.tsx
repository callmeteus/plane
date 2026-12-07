/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { AnchorButton } from "@makeplane/propel/components/anchor-button";
import { Button } from "@makeplane/propel/components/button";
import { EmptyStateDetailed } from "@plane/blocks/empty-state";
import { useTranslation } from "@plane/i18n";
// layouts
import DefaultLayout from "@/layouts/default-layout";

// Production Error Component
interface ProdErrorComponentProps {
  onGoHome: () => void;
  onReload: () => void;
}

export function ProdErrorComponent({ onGoHome, onReload }: ProdErrorComponentProps) {
  const { t } = useTranslation();
  const linkMap = [
    {
      key: "mail_to",
      label: t("common_empty_state.error_page.contact_support"),
      value: "mailto:support@plane.so",
    },
    {
      key: "status",
      label: t("common_empty_state.error_page.status_page"),
      value: "https://status.plane.so/",
    },
    {
      key: "twitter_handle",
      label: "@planepowers",
      value: "https://x.com/planepowers",
    },
  ];
  return (
    <DefaultLayout>
      {/* The blocks illustration is themed through CSS tokens, so no theme lookup is needed here. */}
      <div className="size-full px-6">
        <EmptyStateDetailed
          align="center"
          assetKey="server-error"
          assetClassName="size-40"
          title={t("common_empty_state.error_page.title")}
          description={t("common_empty_state.error_page.description")}
          customButton={
            <div className="flex flex-col items-center gap-4">
              <div className="flex flex-wrap items-center justify-center gap-6">
                {linkMap.map((link) => (
                  <AnchorButton
                    key={link.key}
                    variant="primary"
                    size="sm"
                    href={link.value}
                    target="_blank"
                    rel="noopener noreferrer"
                    label={link.label}
                  />
                ))}
              </div>
              <div className="flex flex-col gap-4 sm:flex-row">
                <Button
                  variant="primary"
                  size="lg"
                  stretch="auto"
                  label={t("common_empty_state.error_page.reload")}
                  onClick={onReload}
                />
                <Button
                  variant="secondary"
                  size="lg"
                  stretch="auto"
                  label={t("power_k.navigation_actions.nav_home")}
                  onClick={onGoHome}
                />
              </div>
            </div>
          }
        />
      </div>
    </DefaultLayout>
  );
}
