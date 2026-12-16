/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { ProjectsOutline } from "@makeplane/propel/icons";
// types
import type { TLogoProps } from "@plane/types";
// helpers
import { cn, getFileURL } from "@plane/utils";

type Props = {
  className?: string;
  logo: TLogoProps;
};

function ProjectLogoImage({ url }: { url: string }) {
  const [hasFailed, setHasFailed] = useState(false);

  if (hasFailed) return <ProjectsOutline className="size-4" />;

  return (
    <img
      src={getFileURL(url) ?? url}
      alt=""
      className="size-5 rounded-sm object-cover"
      onError={() => setHasFailed(true)}
      draggable={false}
    />
  );
}

export function ProjectLogo(props: Props) {
  const { className, logo } = props;

  if (logo.in_use === "image" && logo.image?.url) return <ProjectLogoImage key={logo.image.url} url={logo.image.url} />;

  if (logo.in_use === "icon" && logo.icon)
    return (
      <span
        style={{
          color: logo.icon.color,
        }}
        className={cn("material-symbols-rounded text-body-sm-regular", className)}
      >
        {logo.icon.name}
      </span>
    );

  if (logo.in_use === "emoji" && logo.emoji)
    return (
      <span className={cn("text-body-sm-regular", className)}>
        {logo.emoji.value?.split("-").map((emoji) => String.fromCodePoint(parseInt(emoji, 10)))}
      </span>
    );

  return <span />;
}
