/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Controller, useForm } from "react-hook-form";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { CloseOutline } from "@makeplane/propel/icons";
import { setToast } from "@plane/blocks/toast";
import { getBrandedTitle } from "@plane/utils";
// assets
import defaultFavicon from "@/app/assets/favicon/favicon-32x32.png?url";
// hooks
import { useBranding } from "@/hooks/use-branding";
import { useInstance } from "@/hooks/store";

const NAME_MAX_LENGTH = 64;
const TAGLINE_MAX_LENGTH = 160;
// The web app's default title, as a new tab shows it before any page sets its own
const DEFAULT_TITLE = "Plane | Simple, extensible, open-source project management tool.";

type TBrandingNameFormValues = {
  name: string;
  tagline: string;
};

type Props = {
  name: string;
  tagline: string;
};

/** Browser tab mock: the favicon and the title a fresh tab of the web app shows. */
function BrowserTabPreview(props: { title: string; faviconUrl: string | undefined }) {
  const { title, faviconUrl } = props;
  return (
    <div className="rounded-lg border border-subtle bg-layer-1 p-3">
      <div className="mb-2 text-caption-sm-medium text-tertiary">Browser tab preview</div>
      <div className="flex items-end gap-1 rounded-t-md bg-layer-2 px-2 pt-2">
        <div className="flex max-w-[320px] min-w-0 items-center gap-2 rounded-t-md border border-b-0 border-subtle bg-surface-1 px-3 py-2">
          <img src={faviconUrl ?? defaultFavicon} alt="" className="size-4 shrink-0 object-contain" />
          <span className="truncate text-body-xs-regular text-primary" title={title}>
            {title}
          </span>
          <CloseOutline className="size-3 shrink-0 text-tertiary" aria-hidden="true" />
        </div>
      </div>
    </div>
  );
}

export const BrandingNameForm = observer(function BrandingNameForm(props: Props) {
  const { name, tagline } = props;
  // store hooks
  const { updateBranding } = useInstance();
  const { faviconUrl } = useBranding();
  // form
  const {
    control,
    handleSubmit,
    reset,
    watch,
    formState: { isDirty, isSubmitting },
  } = useForm<TBrandingNameFormValues>({ defaultValues: { name, tagline } });
  const values = watch();
  const previewTitle = getBrandedTitle(DEFAULT_TITLE, { name: values.name, tagline: values.tagline });

  const onSubmit = async (formData: TBrandingNameFormValues) => {
    const data = { name: formData.name.trim(), tagline: formData.tagline.trim() };
    try {
      await updateBranding(data);
      reset(data);
      setToast({ type: "success", title: "Branding saved", message: "Every app now uses the new name." });
    } catch (error) {
      console.error(error);
      setToast({ type: "error", title: "Error", message: "The branding could not be saved. Try again." });
    }
  };

  return (
    <div className="space-y-4">
      <div className="border-b border-subtle pb-1.5">
        <div className="text-body-md-medium text-primary">Name</div>
        <div className="text-body-xs-regular text-tertiary">
          Replaces &quot;Plane&quot; in page titles and on the sign-in and onboarding pages.
        </div>
      </div>
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <Controller
          control={control}
          name="name"
          render={({ field: { value, onChange, ref } }) => (
            <InputField
              id="brand_name"
              name="brand_name"
              size="lg"
              orientation="vertical"
              label="Product name"
              placeholder="Plane"
              value={value}
              onChange={onChange}
              ref={ref}
              maxLength={NAME_MAX_LENGTH}
              hint="Leave empty to use Plane."
            />
          )}
        />
        <Controller
          control={control}
          name="tagline"
          render={({ field: { value, onChange, ref } }) => (
            <InputField
              id="brand_tagline"
              name="brand_tagline"
              size="lg"
              orientation="vertical"
              label="Tagline"
              placeholder="Optional"
              value={value}
              onChange={onChange}
              ref={ref}
              maxLength={TAGLINE_MAX_LENGTH}
              hint="Added to the default page title: “Name | Tagline”."
            />
          )}
        />
      </div>
      <BrowserTabPreview title={previewTitle} faviconUrl={faviconUrl} />
      <Button
        variant="primary"
        size="md"
        stretch="auto"
        onClick={() => {
          void handleSubmit(onSubmit)();
        }}
        loading={isSubmitting}
        disabled={!isDirty}
        label={isSubmitting ? "Saving" : "Save changes"}
      />
    </div>
  );
});
