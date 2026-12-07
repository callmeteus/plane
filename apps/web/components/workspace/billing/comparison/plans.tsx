/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { ChatOutline, MailOutline } from "@makeplane/propel/icons";
import { useTranslation, type TTranslationStore } from "@plane/i18n";
import { EProductSubscriptionEnum } from "@plane/types";
// plane imports
import { cn } from "@plane/utils";

export type TPlanFeatureData = React.ReactNode | boolean | null;

// TODO: we should change this type and use TProductSubscriptionType instead. Need changes in common constants.
export type TPlanePlans = "free" | "one" | "pro" | "business" | "enterprise";

export type TPlanDetail = {
  id: EProductSubscriptionEnum;
  name: React.ReactNode;
  monthlyPrice?: number;
  yearlyPrice?: number;
  monthlyPriceSecondaryDescription?: React.ReactNode;
  yearlyPriceSecondaryDescription?: React.ReactNode;
  buttonCTA?: React.ReactNode;
  isActive: boolean;
};

type TPlanFeatureDetails = {
  title: React.ReactNode;
  description?: React.ReactNode;
  selfHostedDescription?: React.ReactNode;
  comingSoon?: boolean;
  selfHostedOnly?: boolean;
  cloud: Record<TPlanePlans, TPlanFeatureData>;
  "self-hosted"?: Record<TPlanePlans, TPlanFeatureData>;
};

type TPlansComparisonDetails = {
  id: string;
  title: React.ReactNode;
  comingSoon?: boolean;
  cloudOnly?: boolean;
  selfHostedOnly?: boolean;
  features: TPlanFeatureDetails[];
};

type PlanePlans = {
  planDetails: Record<TPlanePlans, TPlanDetail>;
  planHighlights: Record<TPlanePlans, string[]>;
  planComparison: TPlansComparisonDetails[];
};

function ForumIcon({ className }: { className?: string }) {
  return <ChatOutline className={cn(className, "size-5 text-secondary")} />;
}

export function ComingSoonBadge({ className }: { className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      className={cn(
        "w-fit rounded-sm bg-accent-primary px-1.5 py-0.5 text-caption-2xs-semibold whitespace-nowrap text-on-color uppercase",
        className
      )}
    >
      {t("common.coming_soon")}
    </span>
  );
}

export const PLANS_LIST: TPlanePlans[] = ["free", "one", "pro", "business", "enterprise"];

// the translated sentence marks the link text with <0>…</0>
function renderSlaDescription(t: TTranslationStore["t"]) {
  const [before, linkText = "", after = ""] = t(
    "workspace_settings.settings.billing_and_plans.comparison.sla_description"
  ).split(/<0>|<\/0>/);
  return (
    <>
      {before}
      <a href="https://plane.so/talk-to-sales" target="_blank" rel="noopener noreferrer" className="underline">
        {linkText}
      </a>
      {after}
    </>
  );
}

export const getPlansComparisonList = (t: TTranslationStore["t"]): TPlansComparisonDetails[] => [
  {
    id: "project-work-tracking",
    title: t("workspace_settings.settings.billing_and_plans.comparison.project_work_tracking"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.projects"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.add_projects_to_house_work_items_cycles_and_modules"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.work_items"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.add_work_via_work_items_set_properties_for_tracking_and_add_to_cycles_1gyv50"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.comments"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.respond_to_work_items_mention_members_and_brainstorm_together_without_rls6h5"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.cycles"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.track_work_in_timeboxes_with_differing_frequency"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.modules"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.group_replicable_work_in_modules_with_their_own_leads"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.intake"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_suggestions_and_feedback_from_viewers_and_guests_before_you_decide_ls6r"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.estimates"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.measure_effort_in_points_in_a_system_that_works_for_you"
        ),
        cloud: {
          free: t("workspace_settings.settings.billing_and_plans.comparison.basic"),
          one: t("workspace_settings.settings.billing_and_plans.comparison.basic"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.advanced"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.advanced"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.advanced"),
        },
      },
    ],
  },
  {
    id: "project-work-management",
    title: t("workspace_settings.settings.billing_and_plans.comparison.project_work_management"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.bulk_ops"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.add_several_work_items_to_cycles_or_modules_transfer_them_or_edit_thei_eyttf0"
        ),
        cloud: {
          free: false,
          one: t("workspace_settings.settings.billing_and_plans.comparison.limited_props"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.all_props"),
          business: (
            <span className="flex flex-col items-end gap-1 lg:items-center">
              <ComingSoonBadge />
              {t("workspace_settings.settings.billing_and_plans.comparison.work_item_transfers_and_conversions")}
            </span>
          ),
          enterprise: (
            <span className="flex flex-col items-end gap-1 lg:items-center">
              <ComingSoonBadge />
              {t("workspace_settings.settings.billing_and_plans.comparison.work_item_transfers_and_conversions")}
            </span>
          ),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.time_tracking_worklogs"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.track_time_per_work_item_see_aggregated_reports_and_filter_by_need"
        ),
        cloud: {
          free: false,
          one: t("workspace_settings.settings.billing_and_plans.comparison.basic"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.historical_timesheets"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.historical_timesheets_and_approvals"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.historical_timesheets_and_approvals"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.active_cycles"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_all_running_cycles_across_all_projects_or_soon_in_a_single_project"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.work_item_types"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_your_own_work_item_types_with_your_own_properties"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.custom_properties"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_your_own_properties_and_apply_them_to_your_workspace_or_project"
        ),
        cloud: {
          free: false,
          one: false,
          pro: t("workspace_settings.settings.billing_and_plans.comparison.project_level_custom_properties"),
          business: t(
            "workspace_settings.settings.billing_and_plans.comparison.workspace_level_properties_and_roll_ups"
          ),
          enterprise: t(
            "workspace_settings.settings.billing_and_plans.comparison.workspace_level_properties_and_roll_ups"
          ),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.dependencies_in_gantt"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.adjust_timelines_for_dependent_work_items_visually_on_our_gantt_layout"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.work_item_transfers"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.move_a_work_item_from_a_project_or_a_cycle_to_another"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.auto_transfer_cycle_work_items"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.transfer_incomplete_work_items_from_a_completed_cycle_to_the_next_cycl_7m2c5m"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.epics"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.organize_long_term_work_in_epics_that_house_work_items_cycles_and_modu_1amff7"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.initiatives"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_initiatives_to_roll_up_several_epics"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.checkpoints"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.add_markers_to_projects_epics_and_initiatives_to_keep_your_team_on_tra_1403ng"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.module_overview"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.like_cycle_overviews_see_relevant_details_and_progress_charts_for_each_1cwr79"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.auto_assignment_in_modules"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_assignment_rules_for_work_items_in_a_module_including_linear_ro_1g324i"
        ),
        cloud: {
          free: false,
          one: false,
          pro: t("workspace_settings.settings.billing_and_plans.comparison.linear"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.round_robin_and_capacity"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.round_robin_and_capacity"),
        },
      },
      // {
      //   title: "Project Overview",
      //   description: "See just-in-time snapshots of your project with\nessential metrics.",
      //   comingSoon: true,
      //   cloud: {
      //     free: false,
      //     one: false,
      //     pro: true,
      //     business: true,
      //     enterprise: true,
      //   },
      // },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.public_private_and_secret_projects"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.public_projects_are_visible_and_accessible_to_everyone_private_ones_ar_1loqmp"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.state_of_projects"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_all_projects_laid_across_states_that_highlight_those_that_need_att_1bsuxi"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      // {
      //   title: "Project Updates",
      //   description:
      //     "Keep stakeholders in the loop with a dedicated\nspace for updates that everyone in the project can\nsee.",
      //   comingSoon: true,
      //   cloud: {
      //     free: false,
      //     one: false,
      //     pro: true,
      //     business: true,
      //     enterprise: true,
      //   },
      // },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.pre_defined_work_item_templates"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_from_our_available_work_item_templates_that_customize_work_item_1fz07o"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.teamspace_cycles"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_multiple_cycles_in_multiple_projects_at_once"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.project_templates"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.save_states_workflows_automation_and_other_project_settings_into_templ_14r7ci"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.baselines_and_deviations"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.declare_baselines_for_how_your_projects_progress_and_zoom_in_on_deviat_1bnrxp"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.scheduled_comms"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.schedule_reports_notifications_and_messages_to_third_party_tools"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.intake_assignees"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.assign_approved_intake_work_items_to_a_member_by_default"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.custom_slas"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.set_sla_matrices_for_time_sensitive_work_items"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.intake_forms"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.take_intake_work_items_from_externally_accessible_web_forms"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.emails_for_intake"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_an_email_address_for_reporting_work_items_directly_into_a_project_1f60ln"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "visualization",
    title: t("workspace_settings.settings.billing_and_plans.comparison.visualization"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.layouts"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_from_the_list_the_board_the_calendar_the_gantt_or_the_spreadshe_16xcak"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.views"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.save_sort_filter_and_display_options_on_a_layout_to_a_view"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.shared_views"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_a_few_members_to_share_a_view_with"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.publish_views"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.put_a_view_on_the_internet_and_let_your_customers_interact_with_them"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.dashboards_and_widgets"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_your_own_dashboards_with_custom_widgets_and_data_types"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "analytics-reports",
    title: t("workspace_settings.settings.billing_and_plans.comparison.analytics_reports"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.progress_charts"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.track_progress_in_cycles_modules_and_overviews_throughout_plane_withou_17u4k6"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.cycle_reports"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_on_demand_cycle_reports_during_and_after_a_cycle_revisit_reports_a_1479yq"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.insights"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.hindsight_on_demand_insights_foresights"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      // {
      //   title: "Time Capsule",
      //   description: "Go back in your project's timeline and see point-in-\ntime snapshots.",
      //   comingSoon: true,
      //   cloud: {
      //     free: false,
      //     one: false,
      //     pro: false,
      //     business: true,
      //     enterprise: true,
      //   },
      // },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.advanced_pages_analytics"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_who_s_viewing_sharing_and_commenting_on_your_pages_along_with_othe_n805ok"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.custom_reports"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.generate_reports_by_any_dimension_and_metric_across_your_project_or_wo_exjmee"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "navigation",
    title: t("workspace_settings.settings.billing_and_plans.comparison.navigation"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.power_k"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.access_a_keyboard_first_gateway_to_almost_anything_in_plane"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      // {
      //   title: "Search",
      //   description: "Search via natural-language queries, operators, or\nPQL",
      //   cloud: {
      //     free: "Basic text search",
      //     one: "Basic text search",
      //     pro: (
      //       <span className="flex flex-col items-end lg:items-center gap-1">
      //         <span className="bg-[#3f76ff] text-on-color text-caption-2xs-semibold p-0.5 w-fit whitespace-nowrap rounded-xs">
      //           COMING SOON
      //         </span>
      //         Operator capsules from text or PQL
      //       </span>
      //     ),
      //     business: (
      //       <span className="flex flex-col items-end lg:items-center gap-1">
      //         <span className="bg-[#3f76ff] text-on-color text-caption-2xs-semibold p-0.5 w-fit whitespace-nowrap rounded-xs">
      //           COMING SOON
      //         </span>
      //         Operator capsules from text or PQL
      //       </span>
      //     ),
      //     enterprise: (
      //       <span className="flex flex-col items-end lg:items-center gap-1">
      //         <span className="bg-[#3f76ff] text-on-color text-caption-2xs-semibold p-0.5 w-fit whitespace-nowrap rounded-xs">
      //           COMING SOON
      //         </span>
      //         Operator capsules from text or PQL
      //       </span>
      //     ),
      //   },
      // },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.pql"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.write_plane_query_language_in_search_with_support_for_boolean_operator_1yoque"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "workspace-user-management",
    title: t("workspace_settings.settings.billing_and_plans.comparison.workspace_and_user_management"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.member_limit"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.number_of_seats_that_can_use_project_and_work_management_features"
        ),
        selfHostedDescription: t(
          "workspace_settings.settings.billing_and_plans.comparison.number_of_users_that_our_standard_infra_supports_increase_infra_to_get_v7yzjz"
        ),
        cloud: {
          free: "12",
          one: "",
          pro: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
        },
        "self-hosted": {
          free: "~50",
          one: "~50",
          pro: "~200",
          business: "~200",
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.roles"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_from_one_of_four_pre_defined_roles_or_create_custom_ones_with_r_134xwx"
        ),
        cloud: {
          free: t("workspace_settings.settings.billing_and_plans.comparison.basic"),
          one: t("workspace_settings.settings.billing_and_plans.comparison.basic"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.pre_defined_roles"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.rbac"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.gac"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.guests"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.let_some_users_see_everything_or_just_their_work_items_in_a_project"
        ),
        cloud: {
          free: false,
          one: t("workspace_settings.settings.billing_and_plans.comparison.5_per_paid_member"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.5_per_paid_member"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.5_per_paid_member"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.5_per_paid_member"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.approvals"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.set_workspace_project_and_work_item_type_approvals_to_designated_admin_1r4amo"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.admin_interface"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_an_admin_overview_to_manage_workspace_and_project_settings"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.workspace_activity_logs"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_filterable_activity_logs_for_your_entire_workspace"
        ),
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.api_enabled_audit_logs"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_a_full_workspace_audit_log_and_use_apis_to_flag_plane_activity_in_511g6a"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "automations-workflows",
    title: t("workspace_settings.settings.billing_and_plans.comparison.automations_and_workflows"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.trigger_and_action"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_a_trigger_and_a_corresponding_action_per_automation_flow"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.decisions_and_loops_automation"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.use_actions_as_triggers_indefinitely_in_an_automation_flow"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.number_of_automations"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.total_number_of_automation_flows_in_your_workspace"
        ),
        cloud: {
          free: false,
          one: false,
          pro: "5,000",
          business: "10,000",
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
        },
      },
    ],
  },
  {
    id: "knowledge-management",
    title: t("workspace_settings.settings.billing_and_plans.comparison.knowledge_management"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.pages"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.build_knowledge_bases_for_your_teams_which_are_accessible_shareable"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.real_time_collab"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.edit_a_page_together_with_members_in_your_project_team_or_workspace"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.work_item_embeds"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.embed_work_items_from_any_project_you_are_a_member_of"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.link_to_work_items"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.link_pages_in_work_items_in_a_separate_section_in_work_item_details"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.publish"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.put_your_pages_on_the_web_for_external_users_and_let_them_comment_with_x5dscr"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.wiki"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_company_wide_wikis_or_knowledge_bases_without_creating_a_projec_7i8yen"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.exports"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.export_page_content_into_pdfs_or_word_compatible_docs"
        ),
        cloud: {
          free: false,
          one: false,
          pro: t("workspace_settings.settings.billing_and_plans.comparison.one_download_at_a_time"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.queued_downloads"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.queued_downloads"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.templates"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.use_pages_as_templates_for_your_project_team_or_workspace"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.versions"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.see_restorable_version_of_edits_to_your_pages"
        ),
        cloud: {
          free: false,
          one: false,
          pro: t("workspace_settings.settings.billing_and_plans.comparison.2_days"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.3_months"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.unlimited"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.databases_formulas"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.put_databases_and_formulas_into_a_page_without_worrying_about_losing_t_10kx6e"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.nested_pages"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.pages_inside_a_page_organize_your_pages_as_you_see_fit_for_the_progres_drs76w"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: t(
            "workspace_settings.settings.billing_and_plans.comparison.word_compatible_other_format_downloads"
          ),
          enterprise: t(
            "workspace_settings.settings.billing_and_plans.comparison.word_compatible_other_format_downloads"
          ),
        },
      },
    ],
  },
  {
    id: "importers",
    title: t("workspace_settings.settings.billing_and_plans.comparison.importers"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.jira"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.import_your_work_items_and_members_from_jira"
        ),
        cloud: {
          free: t("workspace_settings.settings.billing_and_plans.comparison.without_custom_props"),
          one: t("workspace_settings.settings.billing_and_plans.comparison.without_custom_props"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.github"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.import_your_work_items_and_members_from_github"
        ),
        cloud: {
          free: t("workspace_settings.settings.billing_and_plans.comparison.without_custom_props"),
          one: t("workspace_settings.settings.billing_and_plans.comparison.without_custom_props"),
          pro: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
          business: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.with_custom_props"),
        },
      },
    ],
  },
  {
    id: "integrations",
    title: t("workspace_settings.settings.billing_and_plans.comparison.integrations"),
    comingSoon: true,
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.github"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.sync_plane_work_items_and_states_to_github_work_items_and_states_updat_q3zhrs"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.slack"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_plane_activity_in_slack_and_use_commands_in_slack_to_make_changes_hncale"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.zapier"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.run_if_then_else_automations_using_zapier"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.zendesk"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_plane_work_items_from_zendesk_tickets"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.freshdesk"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.create_plane_work_items_from_freshdesk_tickets"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "storage",
    title: t("workspace_settings.settings.billing_and_plans.comparison.storage"),
    cloudOnly: true,
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.space"),
        description: t("workspace_settings.settings.billing_and_plans.comparison.total_storage_allowed_per_workspace"),
        cloud: {
          free: "5GB",
          one: false,
          pro: "1 TB",
          business: "5 TB",
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.custom"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.max_file_size"),
        description: t("workspace_settings.settings.billing_and_plans.comparison.limit_for_uploads_to_your_workspace"),
        cloud: {
          free: "5 MB",
          one: false,
          pro: "100 MB",
          business: "200 MB",
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.custom"),
        },
      },
    ],
  },
  {
    id: "security",
    title: t("workspace_settings.settings.billing_and_plans.comparison.security"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.saml"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_the_officially_supported_saml_implementation_and_make_plane_secure_kk0bzo"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.oidc"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_the_officially_supported_oidc_implementation_and_make_plane_secure_1r48oe"
        ),
        selfHostedOnly: true,
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.domain_security"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.choose_other_domains_that_can_authenticate_into_your_plane_workspace_o_twsjh6"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.two_factor_authentication_and_passkeys"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.secure_your_plane_workspace_with_device_dependent_two_factor_authentic_wa5ieo"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.password_policy"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.set_custom_password_policies_in_line_with_your_compliance_requirements"
        ),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.ldap"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_our_official_ldap_implementation_and_secure_your_plane_workspace_w_13t04j"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: false,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "self-hosted",
    title: t("workspace_settings.settings.billing_and_plans.comparison.self_hosted"),
    selfHostedOnly: true,
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.god_mode"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.manage_your_self_hosted_plane_instance_better_with_an_instance_admin_i_nfa80w"
        ),
        cloud: {
          free: true,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.one_click_deployment"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.install_and_deploy_your_self_hosted_plane_to_any_private_cloud_with_a_1l4asu"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.digital_ocean_marketplace_app"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_our_digital_ocean_compatible_app_on_their_marketplace"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.heroku_platform_app"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_our_heroku_platform_compatible_app_and_deploy_to_heroku_easily"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.aws_ami"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_our_ami_compatible_app_from_the_aws_marketplace"
        ),
        cloud: {
          free: false,
          one: true,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.private_deployments"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_our_hosted_cloud_app_on_a_private_cloud_managed_by_us"
        ),
        comingSoon: true,
        cloud: {
          free: false,
          one: false,
          pro: false,
          business: false,
          enterprise: true,
        },
      },
    ],
  },
  {
    id: "support",
    title: t("workspace_settings.settings.billing_and_plans.comparison.support"),
    features: [
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.channels"),
        description: t(
          "workspace_settings.settings.billing_and_plans.comparison.get_access_to_one_or_more_support_channels_by_your_plan"
        ),
        cloud: {
          free: (
            <>
              <ForumIcon className="size-4" />
            </>
          ),
          one: (
            <div className="flex items-center gap-1">
              <MailOutline className="size-4 flex-shrink-0" />
              <ForumIcon className="size-4 flex-shrink-0" />
            </div>
          ),
          pro: (
            <div className="flex items-center gap-1">
              <MailOutline className="size-4 flex-shrink-0" />
              <ForumIcon className="size-4 flex-shrink-0" />
              <ChatOutline className="size-4 flex-shrink-0" />
            </div>
          ),
          business: t("workspace_settings.settings.billing_and_plans.comparison.full_suite_professional_services"),
          enterprise: t("workspace_settings.settings.billing_and_plans.comparison.full_suite_professional_services"),
        },
      },
      {
        title: t("workspace_settings.settings.billing_and_plans.comparison.sla"),
        description: renderSlaDescription(t),
        cloud: {
          free: false,
          one: false,
          pro: true,
          business: true,
          enterprise: true,
        },
      },
    ],
  },
];

export const getPlanePlans = (t: TTranslationStore["t"]): PlanePlans => ({
  planDetails: {
    free: {
      id: EProductSubscriptionEnum.FREE,
      name: t("workspace_settings.settings.billing_and_plans.comparison.free"),
      monthlyPrice: 0,
      yearlyPrice: 0,
      isActive: true,
    },
    one: {
      id: EProductSubscriptionEnum.ONE,
      name: "One",
      monthlyPrice: 799,
      yearlyPrice: 799,
      monthlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.per_workspace"),
      yearlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.per_workspace"),
      buttonCTA: t("common.upgrade"),
      isActive: false,
    },
    pro: {
      id: EProductSubscriptionEnum.PRO,
      name: "Pro",
      monthlyPrice: 8,
      yearlyPrice: 6,
      monthlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_monthly"),
      yearlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_yearly"),
      buttonCTA: t("common.upgrade"),
      isActive: true,
    },
    business: {
      id: EProductSubscriptionEnum.BUSINESS,
      name: "Business",
      monthlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_monthly"),
      yearlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_yearly"),
      buttonCTA: t("common.upgrade_cta.talk_to_sales"),
      isActive: false,
    },
    enterprise: {
      id: EProductSubscriptionEnum.ENTERPRISE,
      name: "Enterprise",
      monthlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_monthly"),
      yearlyPriceSecondaryDescription: t("workspace_settings.settings.billing_and_plans.comparison.billed_yearly"),
      buttonCTA: t("common.upgrade_cta.talk_to_sales"),
      isActive: false,
    },
  },
  planHighlights: {
    free: [
      t("workspace_settings.settings.billing_and_plans.comparison.upto_12_users"),
      t("workspace_settings.settings.billing_and_plans.comparison.pages"),
      t("workspace_settings.settings.billing_and_plans.comparison.unlimited_projects"),
      t("workspace_settings.settings.billing_and_plans.comparison.unlimited_cycles_and_modules"),
    ],
    one: [
      t("workspace_settings.settings.billing_and_plans.comparison.upto_50_users"),
      t("workspace_settings.settings.billing_and_plans.comparison.oidc_and_saml"),
      t("workspace_settings.settings.billing_and_plans.comparison.active_cycles_ovhluy"),
      t("workspace_settings.settings.billing_and_plans.comparison.limited_time_tracking"),
    ],
    pro: [
      t("workspace_settings.settings.billing_and_plans.comparison.unlimited_users"),
      t("workspace_settings.settings.billing_and_plans.comparison.custom_work_items_properties"),
      t("workspace_settings.settings.billing_and_plans.comparison.work_item_templates"),
      t("workspace_settings.settings.billing_and_plans.comparison.full_time_tracking"),
    ],
    business: [
      t("workspace_settings.settings.billing_and_plans.comparison.rbac"),
      t("workspace_settings.settings.billing_and_plans.comparison.project_templates"),
      t("workspace_settings.settings.billing_and_plans.comparison.baselines_and_deviations"),
      t("workspace_settings.settings.billing_and_plans.comparison.custom_reports"),
    ],
    enterprise: [
      t("workspace_settings.settings.billing_and_plans.comparison.private_managed_deployments"),
      t("workspace_settings.settings.billing_and_plans.comparison.gac"),
      t("workspace_settings.settings.billing_and_plans.comparison.ldap_support"),
      t("workspace_settings.settings.billing_and_plans.comparison.databases_formulas"),
    ],
  },
  planComparison: getPlansComparisonList(t),
});
