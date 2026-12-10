/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Switch } from "@makeplane/propel/components/switch";
import { AddCubeOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { InstanceService } from "@plane/services";
import type { TInstancePlugin } from "@plane/types";
// components
import { PageWrapper } from "@/components/common/page-wrapper";
// types
import type { Route } from "./+types/page";

const instanceService = new InstanceService();
const PLUGINS_KEY = "INSTANCE_PLUGINS";

const CAPABILITY_LABELS: Record<string, string> = {
  importer: "Importer",
};

function PluginRow(props: { plugin: TInstancePlugin; onToggle: (plugin: TInstancePlugin, enabled: boolean) => void }) {
  const { plugin, onToggle } = props;
  const [isSaving, setIsSaving] = useState(false);
  return (
    <div className="flex items-start justify-between gap-4 rounded-lg border border-subtle bg-layer-2 px-4 py-3">
      <div className="flex min-w-0 items-start gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-layer-1">
          <AddCubeOutline className="size-5 text-secondary" />
        </div>
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-body-sm-medium text-primary">{plugin.name}</span>
            <span className="text-caption-md-regular text-tertiary">v{plugin.version}</span>
            {plugin.capabilities.map((capability) => (
              <Badge key={capability} size="sm" variant="neutral" label={CAPABILITY_LABELS[capability] ?? capability} />
            ))}
          </div>
          <div className="text-body-xs-regular text-tertiary">{plugin.description}</div>
        </div>
      </div>
      <Switch
        size="md"
        checked={plugin.is_enabled}
        disabled={isSaving}
        aria-label={`Enable ${plugin.name}`}
        onCheckedChange={(checked) => {
          setIsSaving(true);
          void Promise.resolve(onToggle(plugin, checked)).finally(() => setIsSaving(false));
        }}
      />
    </div>
  );
}

function PluginsPage() {
  const { data, error, isLoading, mutate } = useSWR(PLUGINS_KEY, () => instanceService.plugins(), {
    revalidateOnFocus: false,
  });

  const handleToggle = async (plugin: TInstancePlugin, enabled: boolean) => {
    try {
      const updated = await instanceService.updatePlugin(plugin.id, enabled);
      await mutate((current) => current?.map((item) => (item.id === updated.id ? updated : item)), {
        revalidate: false,
      });
      setToast({ type: "success", title: `${plugin.name} ${enabled ? "enabled" : "disabled"}` });
    } catch {
      setToast({ type: "error", title: "Could not change the plugin", message: "Try again." });
    }
  };

  return (
    <PageWrapper
      header={{
        title: "Plugins",
        description:
          "Integrations installed on this instance. Turn one on to let workspace admins configure it in their workspace settings (Integrations); projects then link to it.",
      }}
    >
      {isLoading || (!data && !error) ? (
        <Loader className="space-y-3">
          <Loader.Item height="72px" />
          <Loader.Item height="72px" />
        </Loader>
      ) : error ? (
        <div className="text-body-xs-regular text-danger-primary">Could not load the plugins.</div>
      ) : !data?.length ? (
        <div className="text-body-xs-regular text-tertiary">
          No plugins are installed. Plugins are bundled with the API (see PLANE_PLUGINS).
        </div>
      ) : (
        <div className="space-y-3">
          {data.map((plugin) => (
            <PluginRow key={plugin.id} plugin={plugin} onToggle={handleToggle} />
          ))}
        </div>
      )}
    </PageWrapper>
  );
}

export const meta: Route.MetaFunction = () => [{ title: "Plugins - God Mode" }];

export default observer(PluginsPage);
