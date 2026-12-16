/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import useSWR, { useSWRConfig } from "swr";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Button } from "@makeplane/propel/components/button";
import { Switch } from "@makeplane/propel/components/switch";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { InstanceService } from "@plane/services";
import type { TInstancePlugin, TInstancePluginDetail } from "@plane/types";
// components
import { PageWrapper } from "@/components/common/page-wrapper";
import { ExternalApplicationSection } from "@/components/external-applications/section";
import { PLUGINS_KEY, capabilityLabel, pluginKey } from "@/components/plugins/helpers";
import { PluginInstanceSettingsForm } from "@/components/plugins/instance-settings-form";
import { PluginIconTile } from "@/components/plugins/plugin-icon";
import { PluginWorkspacesTable } from "@/components/plugins/workspaces-table";
// types
import type { Route } from "./+types/page";

const instanceService = new InstanceService();

function PluginHeader(props: { plugin: TInstancePluginDetail; onToggle: (enabled: boolean) => Promise<void> }) {
  const { plugin, onToggle } = props;
  const [isSaving, setIsSaving] = useState(false);
  return (
    <div className="flex w-full min-w-0 flex-col items-start gap-4 md:flex-row md:items-center md:justify-between md:gap-8">
      <div className="flex min-w-0 grow items-start gap-3 md:items-center">
        <PluginIconTile icon={plugin.icon} size="lg" />
        <div className="min-w-0 grow space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-h5-semibold text-primary">{plugin.name}</h2>
            <span className="text-caption-md-regular text-tertiary">v{plugin.version}</span>
            {plugin.capabilities.map((capability) => (
              <Badge key={capability} size="sm" variant="neutral" label={capabilityLabel(capability)} />
            ))}
          </div>
          <p className="text-body-sm-regular text-tertiary">{plugin.description}</p>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <span aria-hidden="true" className="text-body-xs-medium text-secondary">
          {plugin.is_enabled ? "Enabled" : "Disabled"}
        </span>
        <Switch
          size="sm"
          checked={plugin.is_enabled}
          disabled={isSaving}
          aria-label={`Enable ${plugin.name}`}
          onCheckedChange={(checked) => {
            setIsSaving(true);
            void onToggle(checked).finally(() => setIsSaving(false));
          }}
        />
      </div>
    </div>
  );
}

function PluginAbout(props: { plugin: TInstancePluginDetail }) {
  const { plugin } = props;
  return (
    <div className="flex flex-col gap-4">
      {plugin.imports.length > 0 && (
        <div className="flex flex-col gap-2">
          <h4 className="text-body-sm-medium text-primary">What it imports</h4>
          <ul className="list-disc space-y-1 pl-5 text-body-xs-regular text-secondary">
            {plugin.imports.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-body-xs-regular text-tertiary">
        {plugin.is_enabled
          ? "Workspace admins turn it on and enter their credentials in Settings → Integrations; project admins then link a project to it in the project's settings."
          : "This plugin is off: workspaces can't use it, and scheduled syncs of linked projects are skipped until it is turned on again."}
        {plugin.capabilities.includes("importer") && " Imports are one-way: changes made in Plane are never sent back."}
      </p>
    </div>
  );
}

const PluginDetailPage = observer(function PluginDetailPage(props: Route.ComponentProps) {
  const { pluginId } = props.params;
  const { mutate: mutateGlobal } = useSWRConfig();
  const {
    data: plugin,
    error,
    mutate,
  } = useSWR(pluginKey(pluginId), () => instanceService.plugin(pluginId), {
    revalidateOnFocus: false,
  });

  const handleSaved = (updated: TInstancePluginDetail) => {
    void mutate(updated, { revalidate: false });
  };

  const handleToggle = async (enabled: boolean) => {
    if (!plugin) return;
    try {
      const updated = await instanceService.updatePlugin(plugin.id, enabled);
      await mutate(updated, { revalidate: false });
      void mutateGlobal<TInstancePlugin[]>(
        PLUGINS_KEY,
        (current) => current?.map((item) => (item.id === updated.id ? updated : item)),
        { revalidate: false }
      );
      setToast({ type: "success", title: `${plugin.name} ${enabled ? "enabled" : "disabled"}` });
    } catch {
      setToast({ type: "error", title: "Could not change the plugin", message: "Try again." });
    }
  };

  if (error)
    return (
      <PageWrapper header={{ title: "Plugin", description: "This plugin is not installed on this instance." }}>
        <Button
          variant="secondary"
          size="md"
          stretch="auto"
          nativeButton={false}
          render={<Link href="/plugins" />}
          label="Back to plugins"
        />
      </PageWrapper>
    );

  if (!plugin)
    return (
      <PageWrapper header={{ title: "Plugin", description: "Loading…" }}>
        <Loader className="space-y-8">
          <Loader.Item height="50px" width="40%" />
          <Loader.Item height="120px" />
          <Loader.Item height="200px" />
        </Loader>
      </PageWrapper>
    );

  return (
    <PageWrapper customHeader={<PluginHeader plugin={plugin} onToggle={handleToggle} />}>
      <div className="flex flex-col gap-10">
        <ExternalApplicationSection title="About" description="What this plugin does and how it is set up.">
          <PluginAbout plugin={plugin} />
        </ExternalApplicationSection>
        <ExternalApplicationSection
          title="Instance options"
          description="Apply to every workspace. A project link's own settings take precedence where both exist."
        >
          {/* remount when the saved values change, so the form starts from them */}
          <PluginInstanceSettingsForm key={JSON.stringify(plugin.settings)} plugin={plugin} onSaved={handleSaved} />
        </ExternalApplicationSection>
        <ExternalApplicationSection
          title="Workspaces"
          description="Which workspaces use this plugin. Open a workspace's settings to change its connection; you need to be an admin of that workspace."
        >
          <PluginWorkspacesTable pluginId={plugin.id} pluginName={plugin.name} />
        </ExternalApplicationSection>
      </div>
    </PageWrapper>
  );
});

export const meta: Route.MetaFunction = () => [{ title: "Plugin - God Mode" }];

export default PluginDetailPage;
