# Plugins (web)

The backend plugin system is described in `apps/api/plane/plugins/README.md`. In the web app a plugin needs **no
code**: its settings forms are rendered from the schemas the API returns. This folder holds the generic UI and an
optional registry of per-plugin extras.

```
apps/web/plugins/
  registry.ts                  PLUGIN_UI_REGISTRY: plugin id → TPluginUI (static imports, part of the build)
  types.ts                     TPluginUI and the props of custom components
  example/                     the example plugin's entry (icon only)
  clickup/                     the ClickUp importer's entry (inline logo only; its forms are generic)
  components/
    settings-form.tsx          PluginSettingsForm: a form from a schema (text/secret/url/email/number/select/boolean,
                               dynamic selects through the options endpoint)
    status-mapping.tsx         PluginStatusMapping: external statuses → project states (status_map field)
    workspace-plugin-card.tsx  card on Settings → Integrations
    workspace-plugin-settings.tsx  a plugin's workspace settings (enable, form, test connection, save)
    project-plugin-settings.tsx    a project's link (form, status mapping, sync now, last sync, unlink, runs)
    sync-runs.tsx              the run history table
    external-source-badge.tsx  "Imported from <plugin> KEY-1" on the work item sidebar
    use-plugin-text.ts         translations with the API's English text as fallback
    plugin-icon.tsx
```

Pages: `app/(all)/[workspaceSlug]/(settings)/settings/(workspace)/integrations/` (workspace admins) and
`app/(all)/[workspaceSlug]/(settings)/settings/projects/[projectId]/integrations/` (project admins). God Mode has
its own pages (`apps/admin/app/(all)/(dashboard)/plugins/`): the list turns plugins on and off, and **Configure**
(`/plugins/<id>`) shows what the plugin imports, a form for its instance options (rendered from
`instance_settings_schema`, `apps/admin/components/plugins/instance-settings-form.tsx`) and the workspaces that use
it, each linking to `<web>/<slug>/settings/integrations/<id>`.

God Mode can't import the web registry, so a plugin's logo is registered twice: in this registry and in
`apps/admin/components/plugins/plugin-icon.tsx` (`PLUGIN_ICONS`, keyed by the manifest `icon`; copies of the logos
live in `apps/admin/components/plugins/logos.tsx`). Without an entry God Mode shows a generic icon.

## Registry entry (optional)

```ts
// apps/web/plugins/acme/index.tsx
import type { TPluginUI } from "../types";
import { AcmeLogo } from "./logo";
import { AcmeBoardPicker } from "./board-picker";
import { AcmeTokenHelp } from "./token-help";

export const ACME_PLUGIN_UI: TPluginUI = {
  // icon on cards, headers and the work item badge (any component taking className)
  icon: AcmeLogo,
  // replaces the generic control of a settings key (workspace and project forms)
  fieldRenderers: { board: AcmeBoardPicker },
  // extra blocks under the generic forms
  WorkspaceSettingsExtra: AcmeTokenHelp,
  // ProjectSettingsExtra: ...
};

// apps/web/plugins/registry.ts
export const PLUGIN_UI_REGISTRY: Record<string, TPluginUI> = {
  example: EXAMPLE_PLUGIN_UI,
  acme: ACME_PLUGIN_UI,
};
```

Shape (`types.ts`):

```ts
type TPluginUI = {
  icon?: React.ComponentType<{ className?: string }>;
  fieldRenderers?: Record<string, React.ComponentType<TPluginFieldRendererProps>>;
  WorkspaceSettingsExtra?: React.ComponentType<TPluginWorkspaceExtraProps>;
  ProjectSettingsExtra?: React.ComponentType<TPluginProjectExtraProps>;
};

type TPluginFieldRendererProps = {
  pluginId: string;
  workspaceSlug: string;
  projectId?: string;
  field: TPluginSettingField;
  value: unknown;
  values: TPluginSettingsValues;
  onChange: (value: unknown) => void;
  disabled: boolean;
  error?: string;
};
type TPluginWorkspaceExtraProps = { workspaceSlug: string; plugin: TWorkspacePlugin; canEdit: boolean };
type TPluginProjectExtraProps = {
  workspaceSlug: string;
  projectId: string;
  plugin: TProjectPluginDetail;
  values: TPluginSettingsValues;
  onChange: (values: TPluginSettingsValues) => void;
  canEdit: boolean;
};
```

A `status_map` field (every importer has one) is rendered by `PluginStatusMapping`, which loads the external
statuses with `GET .../plugins/<id>/statuses/` (sending the form's select/text/url values, e.g. the board just
picked) and lists the project's states. "Automatic" means: same name, else same group, else the default state.

## Texts

Generic strings are under `plugins.*` in `packages/i18n/src/locales/*/integration.json` (and
`project_settings.integrations.*` in `project-settings.json`). A plugin's own texts come from the API in English and
can be translated with optional keys in `integration.json`:

```json
{
  "plugin_catalog": {
    "acme": {
      "name": "Acme",
      "description": "…",
      "fields": {
        "api_token": { "label": "…", "hint": "…" },
        "board": { "label": "…", "options": { "kanban": "…" } }
      }
    }
  }
}
```

`usePluginText(pluginId)` returns the translation when the locale has the key, else the API text. Keep every locale
in sync (`pnpm --filter=@plane/i18n sync:check`, see the `translate` skill).

## Work item badge

`GET .../issues/<id>/` returns `external_source: { plugin, plugin_name, key, url }` for imported work items; the
work item sidebar shows `ExternalSourceBadge`, and activities imported by a plugin read "via <plugin>"
(`components/automation/rules/activity-automation-marker.tsx`).
