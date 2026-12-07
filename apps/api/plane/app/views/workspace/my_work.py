# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Case, F, IntegerField, Q, Value, When

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.db.models import Issue, ProjectMember
from plane.db.models.state import StateGroup

from ..base import BaseAPIView

OPEN_STATE_GROUPS = [StateGroup.BACKLOG.value, StateGroup.UNSTARTED.value, StateGroup.STARTED.value]
PRIORITY_RANK = Case(
    When(priority="urgent", then=Value(0)),
    When(priority="high", then=Value(1)),
    When(priority="medium", then=Value(2)),
    When(priority="low", then=Value(3)),
    default=Value(4),
    output_field=IntegerField(),
)
MAX_RESULTS = 50


class UserMyWorkEndpoint(BaseAPIView):
    """Open work items assigned to the requesting user across every project they are an active member of."""

    use_read_replica = True

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        restricted_guest_projects = ProjectMember.objects.filter(
            workspace__slug=slug,
            member=request.user,
            role=ROLE.GUEST.value,
            is_active=True,
            project__guest_view_all_features=False,
        ).values("project_id")
        issues = (
            Issue.issue_objects.filter(
                workspace__slug=slug,
                issue_assignee__assignee=request.user,
                issue_assignee__deleted_at__isnull=True,
                project__project_projectmember__member=request.user,
                project__project_projectmember__is_active=True,
                state__group__in=OPEN_STATE_GROUPS,
            )
            # restricted guests (guest_view_all_features off) can only open the items they created
            .exclude(Q(project_id__in=restricted_guest_projects) & ~Q(created_by=request.user))
            .annotate(priority_rank=PRIORITY_RANK)
            .distinct()
            .order_by("priority_rank", F("target_date").asc(nulls_last=True), "-updated_at")
        )

        total_count = issues.count()
        results = issues.values(
            "id",
            "name",
            "sequence_id",
            "priority",
            "target_date",
            "project_id",
            "state_id",
            "type_id",
            project_identifier=F("project__identifier"),
            state_name=F("state__name"),
            state_group=F("state__group"),
            state_color=F("state__color"),
            is_epic=F("type__is_epic"),
        )[:MAX_RESULTS]

        return Response({"total_count": total_count, "results": list(results)}, status=status.HTTP_200_OK)
