/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { FC, ReactNode } from "react";
import {
  AlignLeftOutline,
  ArchiveOutline,
  AttachOutline,
  CircleDashedOutline,
  ClockOutline,
  CyclesOutline,
  DocumentationOutline,
  DueDateOutline,
  EstimateOutline,
  GitBranchOutline,
  GlobeOutline,
  GridOutline,
  HashOutline,
  HierarchyOutline,
  InboxOutline,
  IntakeOutline,
  LabelsOutline,
  LinkOutline,
  MembersOutline,
  ModuleOutline,
  PriorityOutline,
  RefreshOutline,
  StartDateOutline,
  StateOutline,
  SubscribeOutline,
  TextOutline,
  TimeTrackingOutline,
  ToDoOutline,
  WorkItemsOutline,
} from "@makeplane/propel/icons";
// components

import type { TTranslationStore } from "@plane/i18n";
import { store } from "@/lib/store-context";
import type { TProjectActivity } from "@plane/types";

type ActivityIconMap = {
  [key: string]: FC<{ className?: string }>;
};
export const iconsMap: ActivityIconMap = {
  priority: PriorityOutline,
  archived_at: ArchiveOutline,
  restored: RefreshOutline,
  link: LinkOutline,
  start_date: StartDateOutline,
  target_date: DueDateOutline,
  label: LabelsOutline,
  inbox: InboxOutline,
  description: AlignLeftOutline,
  assignee: MembersOutline,
  attachment: AttachOutline,
  name: TextOutline,
  state: StateOutline,
  estimate: EstimateOutline,
  cycle: CyclesOutline,
  module: ModuleOutline,
  page: DocumentationOutline,
  network: GlobeOutline,
  identifier: HashOutline,
  timezone: ClockOutline,
  is_project_updates_enabled: SubscribeOutline,
  is_epic_enabled: GridOutline,
  is_workflow_enabled: GitBranchOutline,
  is_time_tracking_enabled: TimeTrackingOutline,
  is_issue_type_enabled: ToDoOutline,
  default: HierarchyOutline,
  module_view: ModuleOutline,
  cycle_view: CyclesOutline,
  issue_views_view: WorkItemsOutline,
  page_view: DocumentationOutline,
  intake_view: IntakeOutline,
  backlog_view: CircleDashedOutline,
};

type TTranslate = TTranslationStore["t"];

// the translated sentence marks the value to highlight with <0>…</0>
const highlighted = (sentence: string) => {
  const [before = "", value = "", after = ""] = sentence.split(/<0>|<\/0>/);
  return (
    <>
      {before}
      <span className="font-medium text-primary">{value}</span>
      {after}
    </>
  );
};

const VERB_KEYS: Record<string, string> = {
  added: "project_activity.verbs.added",
  removed: "project_activity.verbs.removed",
  updated: "project_activity.verbs.updated",
  created: "project_activity.verbs.created",
  deleted: "project_activity.verbs.deleted",
};

const VIEW_NAME_KEYS: Record<string, string> = {
  module_view: "project_activity.views.module",
  cycle_view: "project_activity.views.cycle",
  issue_views_view: "project_activity.views.issue_views",
  page_view: "project_activity.views.page",
  intake_view: "project_activity.views.intake",
  backlog_view: "project_activity.views.backlog",
};

const FEATURE_NAME_KEYS: Record<string, string> = {
  is_project_updates_enabled: "project_activity.features.project_updates",
  is_epic_enabled: "project_activity.features.epics",
  is_workflow_enabled: "project_activity.features.custom_workflow",
  is_time_tracking_enabled: "project_activity.features.time_tracking",
  is_issue_type_enabled: "project_activity.features.work_item_types",
};

export const messages = (
  activity: TProjectActivity,
  t: TTranslate
): { message: string | ReactNode; customUserName?: string } => {
  const activityType = activity.field;
  const newValue = activity.new_value;
  const oldValue = activity.old_value;
  const verb = activity.verb;
  const workspaceDetail = store.workspaceRoot.getWorkspaceById(activity.workspace);

  const translateVerb = (value: string) => (VERB_KEYS[value] ? t(VERB_KEYS[value]) : value);

  const getBooleanActionText = (value: string | undefined) => {
    if (value === "true") return t("project_activity.states.enabled");
    if (value === "false") return t("project_activity.states.disabled");
    return translateVerb(verb);
  };

  const getEnabledText = (value: string | null | undefined) =>
    value ? t("project_activity.states.enabled") : t("project_activity.states.disabled");

  switch (activityType) {
    case "priority":
      return {
        message: highlighted(t("project_activity.priority", { value: newValue || t("project_activity.values.none") })),
      };
    case "archived_at":
      return {
        message: newValue === "restore" ? t("project_activity.restored") : t("project_activity.archived"),
        customUserName: newValue === "archive" ? "Plane" : undefined,
      };
    case "name":
      return {
        message: highlighted(t("project_activity.name", { value: newValue ?? "" })),
      };
    case "description":
      return {
        message: newValue ? t("project_activity.description_updated") : t("project_activity.description_removed"),
      };
    case "start_date":
      return {
        message: newValue
          ? highlighted(t("project_activity.start_date_set", { value: newValue }))
          : t("project_activity.start_date_removed"),
      };
    case "target_date":
      return {
        message: newValue
          ? highlighted(t("project_activity.target_date_set", { value: newValue }))
          : t("project_activity.target_date_removed"),
      };
    case "state":
      return {
        message: highlighted(t("project_activity.state", { value: newValue || t("project_activity.values.none") })),
      };
    case "estimate":
      if (newValue) {
        return { message: highlighted(t("project_activity.estimate_set", { value: newValue })) };
      }
      if (oldValue) {
        return { message: highlighted(t("project_activity.estimate_removed_with_value", { value: oldValue })) };
      }
      return { message: t("project_activity.estimate_removed") };
    case "cycles": {
      const isRemoved = verb === "removed";
      return {
        message: (
          <>
            <span>
              {t(isRemoved ? "project_activity.cycle_from" : "project_activity.cycle_to", {
                verb: translateVerb(verb),
              })}{" "}
            </span>
            {!isRemoved ? (
              <a
                href={`/${workspaceDetail?.slug}/projects/${activity.project}/cycles/${activity.new_identifier}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex font-medium text-primary"
              >
                {activity.new_value}
              </a>
            ) : (
              <span className="font-medium text-primary">
                {activity.old_value || t("project_activity.values.unknown_cycle")}
              </span>
            )}
          </>
        ),
      };
    }
    case "modules": {
      const isRemoved = verb === "removed";
      return {
        message: (
          <>
            <span>
              {t(isRemoved ? "project_activity.module_from" : "project_activity.module_to", {
                verb: translateVerb(verb),
              })}{" "}
            </span>
            <span className="font-medium text-primary">
              {isRemoved ? oldValue : newValue || t("project_activity.values.unknown_module")}
            </span>
          </>
        ),
      };
    }
    case "labels":
      return {
        message: highlighted(
          t("project_activity.label", {
            verb: translateVerb(verb),
            value: newValue || oldValue || t("project_activity.values.untitled_label"),
          })
        ),
      };
    case "inbox":
      return {
        message: t("project_activity.toggled", {
          state: getEnabledText(newValue),
          feature: t("project_activity.features.inbox"),
        }),
      };
    case "page":
      return {
        message: highlighted(
          t(newValue ? "project_activity.page_created" : "project_activity.page_removed", {
            value: newValue || oldValue || t("project_activity.values.untitled_page"),
          })
        ),
      };
    case "network":
      return {
        message: t("project_activity.toggled", {
          state: getEnabledText(newValue),
          feature: t("project_activity.features.network_access"),
        }),
      };
    case "identifier":
      return {
        message: highlighted(
          t("project_activity.identifier", { value: newValue || t("project_activity.values.none") })
        ),
      };
    case "timezone":
      return {
        message: highlighted(
          t("project_activity.timezone", { value: newValue || t("project_activity.values.default") })
        ),
      };
    case "module_view":
    case "cycle_view":
    case "issue_views_view":
    case "page_view":
    case "intake_view":
    case "backlog_view":
      return {
        message: t("project_activity.view_toggled", {
          state: getBooleanActionText(newValue),
          view: t(VIEW_NAME_KEYS[activityType]),
        }),
      };
    case "is_project_updates_enabled":
    case "is_epic_enabled":
    case "is_workflow_enabled":
    case "is_time_tracking_enabled":
    case "is_issue_type_enabled":
      return {
        message: t("project_activity.toggled", {
          state: getBooleanActionText(newValue),
          feature: t(FEATURE_NAME_KEYS[activityType]),
        }),
      };
    default:
      return {
        message: `${translateVerb(verb)} ${activityType?.replace(/_/g, " ")} `,
      };
  }
};
