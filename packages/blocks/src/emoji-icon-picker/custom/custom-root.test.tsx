/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EmojiPicker } from "../emoji-picker";
import { Logo } from "../logo";
import { CustomImageRoot, validateCustomLogoFile } from "./custom-root";

vi.mock("../emoji/emoji", () => ({
  EmojiRoot: () => <div data-testid="emoji-grid">emoji grid</div>,
}));

vi.mock("../icon/icon-root", () => ({
  IconRoot: () => <div data-testid="icon-grid">icon grid</div>,
}));

const imageFile = (type = "image/png", size = 1024) =>
  new File([new Uint8Array(size)], `logo.${type.split("/")[1]}`, { type });

const selectFile = (file: File) =>
  fireEvent.change(screen.getByTestId("custom-logo-input"), { target: { files: [file] } });

beforeEach(() => {
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:preview"), revokeObjectURL: vi.fn() }));
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("validateCustomLogoFile", () => {
  it("accepts raster images up to the limit", () => {
    for (const type of ["image/png", "image/jpeg", "image/webp", "image/gif"]) {
      expect(validateCustomLogoFile(imageFile(type, 1024 * 1024))).toBeNull();
    }
  });

  it("rejects SVG and non-images", () => {
    expect(validateCustomLogoFile(imageFile("image/svg+xml"))).toBe("invalid_type");
    expect(validateCustomLogoFile(imageFile("application/pdf"))).toBe("invalid_type");
  });

  it("rejects files over the limit", () => {
    expect(validateCustomLogoFile(imageFile("image/png", 1024 * 1024 + 1))).toBe("too_large");
    expect(validateCustomLogoFile(imageFile("image/png", 600), 512)).toBe("too_large");
  });
});

describe("EmojiPicker custom tab", () => {
  const renderPicker = (customImage?: Parameters<typeof EmojiPicker>[0]["customImage"]) =>
    render(
      <EmojiPicker
        isOpen
        handleToggle={vi.fn()}
        onChange={vi.fn()}
        label={<span>Pick logo</span>}
        customImage={customImage}
      />
    );

  it("keeps the emoji and icon tabs when the caller can't store an image", () => {
    renderPicker();
    expect(screen.getAllByRole("tab")).toHaveLength(2);
  });

  it("adds a third tab when the caller passes an upload handler", () => {
    renderPicker({ onUpload: vi.fn() });
    expect(screen.getAllByRole("tab")).toHaveLength(3);
  });

  it("opens on the custom tab for an image logo", () => {
    render(
      <EmojiPicker
        isOpen
        handleToggle={vi.fn()}
        onChange={vi.fn()}
        label={<span>Pick logo</span>}
        defaultOpen="image"
        customImage={{ onUpload: vi.fn(), value: { asset_id: "a", url: "https://cdn.example/logo.png" } }}
      />
    );
    expect(screen.getByTestId("custom-logo-input")).toBeDefined();
  });

  it("falls back to the icon tab when asked for the custom tab without an upload handler", () => {
    render(
      <EmojiPicker
        isOpen
        handleToggle={vi.fn()}
        onChange={vi.fn()}
        label={<span>Pick logo</span>}
        defaultOpen="image"
      />
    );
    expect(screen.getByTestId("icon-grid")).toBeDefined();
  });
});

describe("CustomImageRoot", () => {
  it("uploads a valid file and reports the stored image", async () => {
    const stored = { asset_id: "asset-1", url: "/api/assets/v2/static/asset-1/" };
    const onUpload = vi.fn().mockResolvedValue(stored);
    const onChange = vi.fn();
    render(<CustomImageRoot onUpload={onUpload} onChange={onChange} />);

    const file = imageFile();
    selectFile(file);

    await waitFor(() => expect(onChange).toHaveBeenCalledWith(stored));
    expect(onUpload).toHaveBeenCalledWith(file);
  });

  it("does not upload an SVG", () => {
    const onUpload = vi.fn();
    render(<CustomImageRoot onUpload={onUpload} onChange={vi.fn()} />);

    selectFile(imageFile("image/svg+xml"));

    expect(screen.getByRole("alert")).toBeDefined();
    expect(onUpload).not.toHaveBeenCalled();
  });

  it("does not upload a file over the size limit", () => {
    const onUpload = vi.fn();
    render(<CustomImageRoot onUpload={onUpload} onChange={vi.fn()} maxSizeBytes={100} />);

    selectFile(imageFile("image/png", 101));

    expect(screen.getByRole("alert")).toBeDefined();
    expect(onUpload).not.toHaveBeenCalled();
  });

  it("shows an error when the upload fails", async () => {
    const onChange = vi.fn();
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<CustomImageRoot onUpload={vi.fn().mockRejectedValue(new Error("boom"))} onChange={onChange} />);

    selectFile(imageFile());

    expect(await screen.findByRole("alert")).toBeDefined();
    expect(onChange).not.toHaveBeenCalled();
  });

  it("offers Remove only for a current image when the caller handles it", async () => {
    const user = userEvent.setup();
    const onRemove = vi.fn();
    const { rerender } = render(<CustomImageRoot onUpload={vi.fn()} onChange={vi.fn()} onRemove={onRemove} />);
    expect(screen.getAllByRole("button")).toHaveLength(1);

    rerender(
      <CustomImageRoot
        onUpload={vi.fn()}
        onChange={vi.fn()}
        onRemove={onRemove}
        value={{ asset_id: "asset-1", url: "https://cdn.example/logo.png" }}
      />
    );
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(2);
    await user.click(buttons[1]);
    expect(onRemove).toHaveBeenCalledOnce();
  });
});

describe("Logo with a custom image", () => {
  it("renders the image at the logo size", () => {
    const { container } = render(
      <Logo logo={{ in_use: "image", image: { asset_id: "a", url: "https://cdn.example/logo.png" } }} size={20} />
    );
    const image = container.querySelector("img");
    expect(image?.getAttribute("src")).toBe("https://cdn.example/logo.png");
    expect(image?.style.width).toBe("20px");
    expect(image?.style.height).toBe("20px");
  });

  it("shows the fallback when the image fails to load", () => {
    const { container } = render(
      <Logo
        logo={{ in_use: "image", image: { asset_id: "a", url: "https://cdn.example/missing.png" } }}
        imageFallback={<span data-testid="logo-fallback" />}
      />
    );
    const image = container.querySelector("img");
    expect(image).not.toBeNull();
    fireEvent.error(image!);
    expect(screen.getByTestId("logo-fallback")).toBeDefined();
    expect(container.querySelector("img")).toBeNull();
  });

  it("shows the project icon by default when the image fails to load", () => {
    const { container } = render(
      <Logo logo={{ in_use: "image", image: { asset_id: "a", url: "https://cdn.example/missing.png" } }} />
    );
    fireEvent.error(container.querySelector("img")!);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("svg")).not.toBeNull();
  });
});
