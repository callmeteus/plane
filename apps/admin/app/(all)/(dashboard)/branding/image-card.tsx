/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useRef, useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { DeleteOutline, UploadOutline } from "@makeplane/propel/icons";
import { PlaneLockup } from "@plane/blocks/icons";
import { setToast } from "@plane/blocks/toast";
import { cn, getFileURL } from "@plane/utils";
// assets
import defaultAppIcon from "@/app/assets/favicon/apple-touch-icon.png?url";
import defaultFavicon from "@/app/assets/favicon/favicon-32x32.png?url";
// hooks
import { useInstance } from "@/hooks/store";
// local imports
import { validateBrandingImage } from "./helpers";
import type { TBrandingImageSlot } from "./helpers";

type Props = {
  definition: TBrandingImageSlot;
};

const BACKGROUNDS = [
  { id: "light", label: "On light", className: "bg-white" },
  { id: "dark", label: "On dark", className: "bg-[#191919]" },
] as const;

function DefaultImage(props: { definition: TBrandingImageSlot; background: "light" | "dark" }) {
  const { definition, background } = props;
  if (definition.kind === "logo")
    return <PlaneLockup height={20} width={95} className={background === "dark" ? "text-white" : "text-[#191919]"} />;
  return (
    <img
      src={definition.slot === "app_icon" ? defaultAppIcon : defaultFavicon}
      alt=""
      className={definition.slot === "app_icon" ? "size-12 rounded-lg" : "size-6"}
    />
  );
}

/** One branding image: preview on light and dark backgrounds, upload and remove. */
export const BrandingImageCard = observer(function BrandingImageCard(props: Props) {
  const { definition } = props;
  // refs
  const inputRef = useRef<HTMLInputElement>(null);
  // states
  const [isUploading, setIsUploading] = useState(false);
  const [isRemoving, setIsRemoving] = useState(false);
  // store hooks
  const { config, uploadBrandingImage, removeBrandingImage } = useInstance();
  // derived values
  const path = config?.branding?.[definition.urlKey] ?? null;
  const imageUrl = path ? getFileURL(path) : undefined;

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    const problem = await validateBrandingImage(definition, file);
    if (problem) {
      setToast({ type: "error", title: `${definition.title} not uploaded`, message: problem });
      return;
    }
    setIsUploading(true);
    try {
      await uploadBrandingImage(definition.slot, file);
      setToast({ type: "success", title: `${definition.title} updated`, message: "Every app now uses the new image." });
    } catch (error) {
      const message = (error as { error?: string } | undefined)?.error ?? "The image could not be uploaded. Try again.";
      setToast({ type: "error", title: `${definition.title} not uploaded`, message });
    } finally {
      setIsUploading(false);
    }
  };

  const handleRemove = async () => {
    setIsRemoving(true);
    try {
      await removeBrandingImage(definition.slot);
      setToast({ type: "success", title: `${definition.title} removed`, message: "The Plane default is back." });
    } catch {
      setToast({ type: "error", title: "Error", message: "The image could not be removed. Try again." });
    } finally {
      setIsRemoving(false);
    }
  };

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-subtle bg-layer-1 p-4">
      <div className="space-y-1">
        <div className="flex items-center gap-2">
          <div className="text-body-sm-medium text-primary">{definition.title}</div>
          {!imageUrl && <span className="text-caption-sm-regular text-tertiary">Plane default</span>}
        </div>
        <div className="text-body-xs-regular text-secondary">{definition.description}</div>
        <div className="text-caption-sm-regular text-tertiary">{definition.requirements}</div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {BACKGROUNDS.map((background) => (
          <div key={background.id} className="space-y-1">
            <div
              className={cn(
                "flex h-20 items-center justify-center rounded-md border border-subtle px-3",
                background.className
              )}
            >
              {imageUrl ? (
                <img
                  src={imageUrl}
                  alt={`${definition.title} ${background.label.toLowerCase()} background`}
                  className={cn("object-contain", definition.kind === "logo" ? "h-8 max-w-full" : "size-10")}
                />
              ) : (
                <DefaultImage definition={definition} background={background.id} />
              )}
            </div>
            <div className="text-caption-sm-regular text-tertiary">{background.label}</div>
          </div>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <input
          ref={inputRef}
          type="file"
          className="hidden"
          accept={definition.accept}
          aria-label={`Upload ${definition.title.toLowerCase()}`}
          onChange={(event) => {
            const file = event.target.files?.[0];
            // pick the same file again after an error
            event.target.value = "";
            void handleFile(file);
          }}
        />
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          icon={<Icon icon={UploadOutline} />}
          loading={isUploading}
          disabled={isRemoving}
          label={imageUrl ? "Replace" : "Upload"}
          onClick={() => inputRef.current?.click()}
        />
        {imageUrl && (
          <Button
            variant="ghost"
            size="md"
            stretch="auto"
            icon={<Icon icon={DeleteOutline} />}
            loading={isRemoving}
            disabled={isUploading}
            label="Remove"
            onClick={() => {
              void handleRemove();
            }}
          />
        )}
      </div>
    </div>
  );
});
