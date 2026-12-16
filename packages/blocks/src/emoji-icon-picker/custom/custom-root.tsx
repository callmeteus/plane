/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useEffect, useRef, useState } from "react";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { DeleteOutline, ImageOutline, UploadOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
import { getFileURL } from "@plane/utils";
import type { CustomLogoImageConfig, LogoImageValue } from "../helper";
import { CUSTOM_LOGO_IMAGE_TYPES, CUSTOM_LOGO_MAX_SIZE_BYTES } from "../helper";

type CustomImageRootProps = CustomLogoImageConfig & {
  onChange: (value: LogoImageValue) => void;
};

type TCustomImageError = "invalid_type" | "too_large" | "upload_failed";

/** Checks the file before uploading it; returns the error key, if any. */
export function validateCustomLogoFile(
  file: File,
  maxSizeBytes = CUSTOM_LOGO_MAX_SIZE_BYTES
): TCustomImageError | null {
  if (!CUSTOM_LOGO_IMAGE_TYPES.includes(file.type)) return "invalid_type";
  if (file.size > maxSizeBytes) return "too_large";
  return null;
}

/** Whether the image at `src` is (close to) square; resolves true when it can't be measured. */
const isSquareImage = (src: string) =>
  new Promise<boolean>((resolve) => {
    const image = new Image();
    image.addEventListener("load", () => {
      const { naturalWidth: width, naturalHeight: height } = image;
      resolve(!width || !height || Math.abs(width - height) / Math.max(width, height) < 0.05);
    });
    image.addEventListener("error", () => resolve(true));
    image.src = src;
  });

export function CustomImageRoot(props: CustomImageRootProps) {
  const { value, onUpload, onRemove, onChange, maxSizeBytes = CUSTOM_LOGO_MAX_SIZE_BYTES } = props;
  const { t } = useTranslation();
  const inputRef = useRef<HTMLInputElement>(null);
  // the file being previewed, so a late square check of an earlier file is ignored
  const pendingPreviewRef = useRef<string | null>(null);
  // states
  const [localPreview, setLocalPreview] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<TCustomImageError | null>(null);
  const [isNotSquare, setIsNotSquare] = useState(false);
  const [failedSrc, setFailedSrc] = useState<string | null>(null);

  // revoke the object URL of the local preview when it is replaced or the tab unmounts
  useEffect(
    () => () => {
      if (localPreview) URL.revokeObjectURL(localPreview);
    },
    [localPreview]
  );

  const currentSrc = value?.url ? (getFileURL(value.url) ?? value.url) : null;
  const previewSrc = localPreview ?? currentSrc;
  const showPreview = !!previewSrc && failedSrc !== previewSrc;

  const handleFileChange = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    // reset the input so picking the same file again fires a change
    event.target.value = "";
    if (!file) return;

    const validationError = validateCustomLogoFile(file, maxSizeBytes);
    setError(validationError);
    if (validationError) return;

    const objectUrl = URL.createObjectURL(file);
    pendingPreviewRef.current = objectUrl;
    setLocalPreview(objectUrl);
    setIsNotSquare(false);
    // the square check is only a hint, so it doesn't hold up the upload
    void isSquareImage(objectUrl).then((isSquare) => {
      if (pendingPreviewRef.current === objectUrl) setIsNotSquare(!isSquare);
      return isSquare;
    });
    setIsUploading(true);
    try {
      const uploaded = await onUpload(file);
      onChange(uploaded);
    } catch (uploadError) {
      console.error("Error uploading the custom logo:", uploadError);
      setError("upload_failed");
      pendingPreviewRef.current = null;
      setLocalPreview(null);
      setIsNotSquare(false);
    } finally {
      setIsUploading(false);
    }
  };

  const handleRemove = () => {
    pendingPreviewRef.current = null;
    setLocalPreview(null);
    setIsNotSquare(false);
    setError(null);
    onRemove?.();
  };

  const maxSizeLabel = `${Math.round((maxSizeBytes / (1024 * 1024)) * 10) / 10} MB`;
  const hasImage = !!value?.asset_id || !!value?.url;

  return (
    <div className="flex h-full flex-col items-center justify-center gap-4 px-2 py-4 text-center">
      <div className="grid size-20 shrink-0 place-items-center overflow-hidden rounded-lg border border-subtle bg-layer-2">
        {showPreview ? (
          <img
            src={previewSrc}
            alt={t("emoji_icon_picker.custom.preview_alt")}
            className="size-full object-cover"
            onError={() => setFailedSrc(previewSrc)}
            draggable={false}
          />
        ) : (
          <Icon icon={ImageOutline} tint="placeholder" />
        )}
      </div>
      <p className="max-w-60 text-body-xs-regular text-tertiary">
        {t("emoji_icon_picker.custom.hint", { size: maxSizeLabel })}
      </p>
      {error && (
        <p role="alert" className="max-w-60 text-body-xs-regular text-danger-primary">
          {t(`emoji_icon_picker.custom.errors.${error}`, { size: maxSizeLabel })}
        </p>
      )}
      {!error && isNotSquare && (
        <p className="max-w-60 text-body-xs-regular text-warning-primary">{t("emoji_icon_picker.custom.not_square")}</p>
      )}
      <input
        ref={inputRef}
        type="file"
        accept={CUSTOM_LOGO_IMAGE_TYPES.join(",")}
        className="hidden"
        onChange={(event) => void handleFileChange(event)}
        data-testid="custom-logo-input"
      />
      <div className="flex items-center gap-2">
        <Button
          variant="secondary"
          size="sm"
          stretch="auto"
          icon={<Icon icon={UploadOutline} />}
          loading={isUploading}
          label={
            isUploading
              ? t("emoji_icon_picker.custom.uploading")
              : hasImage
                ? t("emoji_icon_picker.custom.replace")
                : t("emoji_icon_picker.custom.upload")
          }
          onClick={() => inputRef.current?.click()}
        />
        {hasImage && onRemove && !isUploading && (
          <Button
            variant="ghost"
            size="sm"
            stretch="auto"
            icon={<Icon icon={DeleteOutline} />}
            label={t("emoji_icon_picker.custom.remove")}
            onClick={handleRemove}
          />
        )}
      </div>
    </div>
  );
}
