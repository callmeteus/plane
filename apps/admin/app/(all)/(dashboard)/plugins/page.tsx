/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR from "swr";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Icon } from "@makeplane/propel/components/icon";
import { Switch } from "@makeplane/propel/components/switch";
import { PreferencesOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { InstanceService } from "@plane/services";
import type { TInstancePlugin } from "@plane/types";
// components
import { PageWrapper } from "@/components/common/page-wrapper";
import { PLUGINS_KEY, capabilityLabel, pluginHref } from "@/components/plugins/helpers";
import { PluginIconTile } from "@/components/plugins/plugin-icon";
// types
import type { Route } from "./+types/page";

const instanceService = new InstanceService();

function PluginRow(props: { plugin: TInstancePlugin; onToggle: (plugin: TInstancePlugin, enabled: boolean) => void }) {
  const { plugin, onToggle } = props;
  const [isSaving, setIsSaving] = useState(false);
  return (
    <div className="flex flex-col items-start justify-between gap-4 rounded-lg border border-subtle bg-layer-2 px-4 py-3 md:flex-row md:items-center">
      <div className="flex min-w-0 items-start gap-3">
        <PluginIconTile icon={plugin.icon} />
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-body-sm-medium text-primary">{plugin.name}</span>
            <span className="text-caption-md-regular text-tertiary">v{plugin.version}</span>
            {plugin.capabilities.map((capability) => (
              <Badge key={capability} size="sm" variant="neutral" label={capabilityLabel(capability)} />
            ))}
          </div>
          <div className="text-body-xs-regular text-tertiary">{plugin.description}</div>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-4">
        {plugin.is_enabled && (
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            nativeButton={false}
            render={<Link href={pluginHref(plugin.id)} aria-label={`Configure ${plugin.name}`} />}
            icon={<Icon icon={PreferencesOutline} tint="tertiary" />}
            label="Configure"
          />
        )}
        <Switch
          size="sm"
          checked={plugin.is_enabled}
          disabled={isSaving}
          aria-label={`Enable ${plugin.name}`}
          onCheckedChange={(checked) => {
            setIsSaving(true);
            void Promise.resolve(onToggle(plugin, checked)).finally(() => setIsSaving(false));
          }}
        />
      </div>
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
          "Integrations installed on this instance. Turn one on to let workspace admins configure it in their workspace settings (Integrations); projects then link to it. Configure sets its instance options and shows which workspaces use it.",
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
