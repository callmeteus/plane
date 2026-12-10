/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// local imports
import type { TPluginWorkspaceExtraProps } from "../types";

export const JIRA_API_TOKEN_URL = "https://id.atlassian.com/manage-profile/security/api-tokens";

/** Steps to connect a Jira Cloud site, under the workspace settings form. */
export function JiraConnectionHelp(_props: TPluginWorkspaceExtraProps) {
  const { t } = useTranslation();

  return (
    <div className="flex flex-col gap-2 rounded-md border border-subtle px-4 py-3">
      <h4 className="text-body-sm-medium text-primary">{t("plugin_catalog.jira.help.title")}</h4>
      <ol className="flex list-decimal flex-col gap-1 pl-5 text-body-xs-regular text-secondary">
        <li>{t("plugin_catalog.jira.help.step_site")}</li>
        <li>
          {t("plugin_catalog.jira.help.step_token")}{" "}
          <a
            href={JIRA_API_TOKEN_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent-primary hover:underline"
          >
            {t("plugin_catalog.jira.help.create_token")}
          </a>
        </li>
        <li>{t("plugin_catalog.jira.help.step_email")}</li>
        <li>{t("plugin_catalog.jira.help.step_board")}</li>
      </ol>
    </div>
  );
}
