# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest

from plane.utils.issue_filters import filter_exclude_state_group, filter_updated_at, issue_filters


@pytest.mark.unit
class TestFilterUpdatedAt:
    """Regression test for the "Updated At" filter bug — the filter was
    applying to the `created_at` column instead of `updated_at`, so work
    items updated today but created earlier never showed up under
    `Updated At -> is -> today`. See issue #9316."""

    def test_get_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        # The filter must key on updated_at, not created_at. A bare date goes through
        # date_filter's single-value branch, which appends a lookup suffix
        # (updated_at__date__contains), so match on the prefix rather than the exact key.
        assert any(key.startswith("updated_at__date") for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_csv_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-25,2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_post_method_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": ["2026-06-26"]}
        filter_updated_at(params, issue_filter, method="POST")
        assert all("updated_at" in key for key in issue_filter)
        assert not any("created_at" in key for key in issue_filter)

    def test_get_method_with_prefix_targets_updated_at_column(self):
        issue_filter = {}
        params = {"updated_at": "2026-06-26"}
        filter_updated_at(params, issue_filter, method="GET", prefix="cycle_issue__")
        keys = list(issue_filter)
        assert any("cycle_issue__updated_at" in k for k in keys)
        assert not any("created_at" in k for k in keys)

    def test_empty_get_filter_is_noop(self):
        issue_filter = {}
        params = {"updated_at": ""}
        filter_updated_at(params, issue_filter, method="GET")
        assert issue_filter == {}


@pytest.mark.unit
class TestFilterExcludeStateGroup:
    """`exclude_state_group` leaves out work items in the given state groups. The project Backlog page and the
    work items list (with the backlog view on) split a project's work items with it."""

    def test_excluding_backlog_keeps_every_other_group(self):
        filters = issue_filters({"exclude_state_group": "backlog"}, "GET")
        assert filters == {"state__group__in": ["unstarted", "started", "completed", "cancelled"]}

    def test_excluding_every_other_group_keeps_only_backlog(self):
        filters = issue_filters({"exclude_state_group": "unstarted,started,completed,cancelled"}, "GET")
        assert filters == {"state__group__in": ["backlog"]}

    def test_narrows_an_explicit_state_group_filter(self):
        # the list asks for one group's next page with `state_group`; the exclusion still applies on top of it
        assert issue_filters({"state_group": "backlog,started", "exclude_state_group": "backlog"}, "GET") == {
            "state__group__in": ["started"]
        }
        assert issue_filters({"state_group": "backlog", "exclude_state_group": "backlog"}, "GET") == {
            "state__group__in": []
        }

    def test_narrows_the_type_filter(self):
        filters = issue_filters({"type": "active", "exclude_state_group": "unstarted"}, "GET")
        assert filters == {"state__group__in": ["started"]}

    def test_empty_or_null_value_is_noop(self):
        assert issue_filters({"exclude_state_group": ""}, "GET") == {}
        assert issue_filters({"exclude_state_group": "null"}, "GET") == {}

    def test_keeps_the_prefix(self):
        filters = issue_filters({"exclude_state_group": "backlog"}, "GET", prefix="issue__")
        assert filters == {"issue__state__group__in": ["unstarted", "started", "completed", "cancelled"]}

    def test_post_method_accepts_a_list(self):
        filters = issue_filters({"exclude_state_group": ["backlog", "cancelled"]}, "POST")
        assert filters == {"state__group__in": ["unstarted", "started", "completed"]}

    def test_direct_call_without_other_filters(self):
        issue_filter = {}
        filter_exclude_state_group({"exclude_state_group": "completed,cancelled"}, issue_filter, "GET")
        assert issue_filter == {"state__group__in": ["backlog", "unstarted", "started"]}
