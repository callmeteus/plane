/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import type { BaseSyntheticEvent } from "react";
import Link from "next/link";
import { useFormState } from "react-hook-form";
import type { Control, FieldValues } from "react-hook-form";
// plane internal packages
import { Button } from "@makeplane/propel/components/button";
// components
import { ConfirmDiscardModal } from "@/components/common/confirm-discard-modal";
import type { TControllerInputFormField } from "@/components/common/controller-input";
import { ControllerInput } from "@/components/common/controller-input";
import type { TControllerSwitchFormField } from "@/components/common/controller-switch";
import { ControllerSwitch } from "@/components/common/controller-switch";
import type { TCopyField } from "@/components/common/copy-field";
// local
import { PlaneProvidedDetails } from "./plane-provided-details";

type Props<T extends FieldValues> = {
  providerName: string;
  control: Control<T>;
  formFields: TControllerInputFormField<T>[];
  // the "refresh user attributes during sign in" switch; left out where switches save on their own
  switchField?: TControllerSwitchFormField<T>;
  onSave: (e?: BaseSyntheticEvent) => Promise<void>;
  serviceDetails: TCopyField[];
  // providers with web-only callback URLs list them separately under a "Web" heading
  webServiceDetails?: TCopyField[];
  // where "Go back" leads
  backHref?: string;
};

export function OAuthProviderForm<T extends FieldValues>(props: Props<T>) {
  const {
    providerName,
    control,
    formFields,
    switchField,
    onSave,
    serviceDetails,
    webServiceDetails,
    backHref = "/authentication",
  } = props;
  // form state
  const { isDirty, isSubmitting } = useFormState({ control });
  // states
  const [isDiscardChangesModalOpen, setIsDiscardChangesModalOpen] = useState(false);

  const handleGoBack = (e: React.MouseEvent<HTMLAnchorElement, MouseEvent>) => {
    if (isDirty) {
      e.preventDefault();
      setIsDiscardChangesModalOpen(true);
    }
  };

  return (
    <>
      <ConfirmDiscardModal
        isOpen={isDiscardChangesModalOpen}
        onDiscardHref={backHref}
        handleClose={() => setIsDiscardChangesModalOpen(false)}
      />
      <div className="flex flex-col gap-8">
        <div className="grid w-full grid-cols-2 gap-x-8 gap-y-8">
          <div className="col-span-2 flex flex-col gap-y-4 pt-1 md:col-span-1">
            <div className="text-h6-medium text-primary">{providerName}-provided details for Plane</div>
            {formFields.map((field) => (
              <ControllerInput
                key={field.key}
                control={control}
                type={field.type}
                name={field.key}
                label={field.label}
                description={field.description}
                placeholder={field.placeholder}
                error={field.error}
                required={field.required}
              />
            ))}
            {switchField && <ControllerSwitch control={control} field={switchField} />}
            <div className="flex flex-col gap-1 pt-4">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  size="md"
                  stretch="auto"
                  onClick={(e) => void onSave(e)}
                  loading={isSubmitting}
                  disabled={!isDirty}
                  label={isSubmitting ? "Saving" : "Save changes"}
                />
                <Button
                  variant="secondary"
                  size="md"
                  stretch="auto"
                  nativeButton={false}
                  render={<Link href={backHref} onClick={handleGoBack} />}
                  label="Go back"
                />
              </div>
            </div>
          </div>
          <div className="col-span-2 md:col-span-1">
            <PlaneProvidedDetails
              providerName={providerName}
              serviceDetails={serviceDetails}
              webServiceDetails={webServiceDetails}
            />
          </div>
        </div>
      </div>
    </>
  );
}
