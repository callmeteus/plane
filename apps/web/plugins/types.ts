/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type React from "react";
import type { TPluginSettingField, TPluginSettingsValues, TProjectPluginDetail, TWorkspacePlugin } from "@plane/types";

/** Props of a field renderer: replaces the generic control of one settings field. */
export type TPluginFieldRendererProps = {
  pluginId: string;
  workspaceSlug: string;
  /** Set for project (link) settings. */
  projectId?: string;
  field: TPluginSettingField;
  value: unknown;
  /** Every value of the form (e.g. for fields that depend on others). */
  values: TPluginSettingsValues;
  onChange: (value: unknown) => void;
  disabled: boolean;
  error?: string;
};

/** Props of a custom block shown under the generic workspace settings form. */
export type TPluginWorkspaceExtraProps = {
  workspaceSlug: string;
  plugin: TWorkspacePlugin;
  canEdit: boolean;
};

/** Props of a custom block shown under the generic project link form. */
export type TPluginProjectExtraProps = {
  workspaceSlug: string;
  projectId: string;
  plugin: TProjectPluginDetail;
  values: TPluginSettingsValues;
  onChange: (values: TPluginSettingsValues) => void;
  canEdit: boolean;
};

/**
 * What a plugin adds to the web app. Everything is optional: without an entry the plugin gets a generic icon and
 * forms rendered from its settings schema.
 */
export type TPluginUI = {
  /** Icon shown on cards and headers (any component that takes a className). */
  icon?: React.ComponentType<{ className?: string }>;
  /** Controls for specific settings keys (workspace and project forms), replacing the generic control. */
  fieldRenderers?: Record<string, React.ComponentType<TPluginFieldRendererProps>>;
  /** Extra block under the workspace settings form (e.g. instructions to create a token). */
  WorkspaceSettingsExtra?: React.ComponentType<TPluginWorkspaceExtraProps>;
  /** Extra block under the project link form. */
  ProjectSettingsExtra?: React.ComponentType<TPluginProjectExtraProps>;
};
