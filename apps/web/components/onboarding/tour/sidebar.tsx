/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// plane imports
import { CyclesOutline, ModuleOutline, PagesOutline, ViewsOutline, WorkItemsOutline } from "@makeplane/propel/icons";
import type { ISvgIcons } from "@plane/blocks/icons";
import { useTranslation } from "@plane/i18n";
// hooks
import { useBranding } from "@/hooks/use-branding";
// types
import type { TTourSteps } from "./root";

const sidebarOptions: {
  key: TTourSteps;
  i18n_label: string;
  Icon: React.FC<ISvgIcons>;
}[] = [
  {
    key: "work-items",
    i18n_label: "work_items",
    Icon: WorkItemsOutline,
  },
  {
    key: "cycles",
    i18n_label: "cycles",
    Icon: CyclesOutline,
  },
  {
    key: "modules",
    i18n_label: "modules",
    Icon: ModuleOutline,
  },
  {
    key: "views",
    i18n_label: "views",
    Icon: ViewsOutline,
  },
  {
    key: "pages",
    i18n_label: "pages",
    Icon: PagesOutline,
  },
];

type Props = {
  step: TTourSteps;
  setStep: React.Dispatch<React.SetStateAction<TTourSteps>>;
};

export const TourSidebar = observer(function TourSidebar({ step, setStep }: Props) {
  const { t } = useTranslation();
  const { name: brandName } = useBranding();
  return (
    <div className="col-span-3 hidden bg-surface-2 p-8 lg:block">
      <h3 className="text-h6-medium">
        {t("onboarding.tour.sidebar.title")}
        <br />
        {t("onboarding.tour.sidebar.subtitle", { brand: brandName })}
      </h3>
      <div className="mt-8 space-y-5">
        {sidebarOptions.map((option) => (
          // oxlint-disable-next-line jsx_a11y/click-events-have-key-events
          <h5
            key={option.key}
            className={`flex cursor-pointer items-center gap-2 border-l-[3px] py-0.5 pr-2 pl-3 text-body-xs-medium capitalize ${
              step === option.key ? "border-accent-strong text-accent-primary" : "border-transparent text-secondary"
            }`}
            onClick={() => setStep(option.key)}
            // oxlint-disable-next-line jsx_a11y/prefer-tag-over-role
            role="button"
          >
            <option.Icon className="h-4 w-4" aria-hidden="true" />
            {t(option.i18n_label)}
          </h5>
        ))}
      </div>
    </div>
  );
});
