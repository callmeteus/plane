/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { observer } from "mobx-react";
import { RefreshOutline } from "@makeplane/propel/icons";
// types
import type { TNameDescriptionLoader } from "@plane/types";
import { useTranslation } from "@plane/i18n";

type Props = {
  isSubmitting: TNameDescriptionLoader;
};

export const NameDescriptionUpdateStatus = observer(function NameDescriptionUpdateStatus(props: Props) {
  const { isSubmitting } = props;
  // translation
  const { t } = useTranslation();

  return (
    <>
      <div
        className={`flex items-center gap-x-2 transition-all duration-300 ${
          isSubmitting === "saved" ? "fade-out" : "fade-in"
        }`}
      >
        {isSubmitting !== "submitted" && isSubmitting !== "saved" && (
          <RefreshOutline className="size-3.5 animate-spin text-tertiary" />
        )}
        <span className="text-body-xs-regular text-tertiary">
          {isSubmitting === "submitting" ? t("issue.detail.saving_status") : t("issue.detail.saved_status")}
        </span>
      </div>
    </>
  );
});
