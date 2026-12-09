# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Automation rules API (project and workspace scope), the catalog and manual runs.

Project rules: ``/api/workspaces/<slug>/projects/<project_id>/automations/`` — project admins (and workspace admins
who are members of the project) write; project members (Admin / Member) read rules and runs.

Workspace rules: ``/api/workspaces/<slug>/automations/`` — workspace admins write; workspace members (Admin /
Member) read. Runs of work items in projects a non-admin isn't a member of are left out.

The rules run in ``plane.utils.automation.engine``.
"""

# Python imports
import uuid

# Django imports
from django.db import transaction
from django.db.models import Max, Q

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.serializers.automation import AutomationRuleWriteSerializer, serialize_rule, serialize_run
from plane.app.views.base import BaseAPIView
from plane.db.models import AutomationRule, AutomationRun, Issue, Project, ProjectMember, Workspace, WorkspaceMember
from plane.utils.automation import registry as R
from plane.utils.automation.conditions import ORIGIN_USER
from plane.utils.automation.engine import rules_for
from plane.utils.automation.items import display_name
from plane.utils.automation.scheduler import compute_next_run

SORT_ORDER_STEP = 10000
DEFAULT_SORT_ORDER = 65535
RUNS_PER_PAGE = 50
MAX_RUNS_PER_PAGE = 100
RUN_STATUSES = {choice for choice, _ in AutomationRun.STATUS_CHOICES}


def _not_found(what="Automation"):
    return Response({"error": f"{what} not found"}, status=status.HTTP_404_NOT_FOUND)


def _is_workspace_admin(user, slug):
    return WorkspaceMember.objects.filter(
        workspace__slug=slug, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _is_project_admin(user, slug, project_id):
    members = ProjectMember.objects.filter(workspace__slug=slug, project_id=project_id, member=user, is_active=True)
    if members.filter(role=ROLE.ADMIN.value).exists():
        return True
    return members.exists() and _is_workspace_admin(user, slug)


class _RuleScope:
    """The rules of one scope: a project's, or the workspace's."""

    def __init__(self, request, slug, project_id=None):
        self.request = request
        self.slug = slug
        self.workspace = Workspace.objects.filter(slug=slug).first()
        self.project = (
            Project.objects.filter(pk=project_id, workspace__slug=slug, archived_at__isnull=True).first()
            if project_id
            else None
        )
        self.is_project = project_id is not None

    @property
    def missing(self):
        return self.workspace is None or (self.is_project and self.project is None)

    def rules(self):
        queryset = AutomationRule.objects.filter(workspace=self.workspace)
        if self.is_project:
            return queryset.filter(scope=AutomationRule.SCOPE_PROJECT, project=self.project)
        return queryset.filter(scope=AutomationRule.SCOPE_WORKSPACE)

    def can_edit(self):
        if self.is_project:
            return _is_project_admin(self.request.user, self.slug, self.project.id)
        return _is_workspace_admin(self.request.user, self.slug)

    def runs(self):
        runs = AutomationRun.objects.filter(rule__in=self.rules()).select_related("rule", "issue", "issue__project")
        if not self.is_project and not _is_workspace_admin(self.request.user, self.slug):
            member_projects = ProjectMember.objects.filter(
                member=self.request.user, workspace=self.workspace, is_active=True
            ).values("project_id")
            runs = runs.filter(Q(issue__isnull=True) | Q(issue__project_id__in=member_projects))
        return runs

    def serializer(self, data, instance=None):
        return AutomationRuleWriteSerializer(
            instance,
            data=data,
            partial=instance is not None,
            context={
                "workspace": self.workspace,
                "project": self.project,
                "request_host": self.request.get_host(),
            },
        )

    def next_sort_order(self):
        largest = self.rules().aggregate(largest=Max("sort_order"))["largest"]
        return DEFAULT_SORT_ORDER if largest is None else largest + SORT_ORDER_STEP


def _save(rule, scheduling_changed):
    if scheduling_changed or rule.next_run_at is None:
        rule.next_run_at = compute_next_run(rule)
    rule.save()
    return rule


def _scheduling_signature(rule):
    return (rule.is_enabled, rule.trigger_type, repr(rule.trigger_config))


# --------------------------------------------------------------------------------------------------------------
# Shared handlers
# --------------------------------------------------------------------------------------------------------------


def list_rules(scope):
    if scope.missing:
        return _not_found("Project" if scope.is_project else "Workspace")
    can_edit = scope.can_edit()
    rules = scope.rules().order_by("sort_order", "created_at")
    return Response({"results": [serialize_rule(rule, can_edit) for rule in rules]}, status=status.HTTP_200_OK)


def create_rule(scope):
    if scope.missing:
        return _not_found("Project" if scope.is_project else "Workspace")
    serializer = scope.serializer(scope.request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    rule = AutomationRule(
        workspace=scope.workspace,
        project=scope.project,
        scope=AutomationRule.SCOPE_PROJECT if scope.is_project else AutomationRule.SCOPE_WORKSPACE,
    )
    serializer.apply(rule)
    if "sort_order" not in serializer.validated_data:
        rule.sort_order = scope.next_sort_order()
    _save(rule, scheduling_changed=True)
    return Response(serialize_rule(rule, can_edit=True), status=status.HTTP_201_CREATED)


def get_rule(scope, pk):
    if scope.missing:
        return _not_found()
    rule = scope.rules().filter(pk=pk).first()
    if rule is None:
        return _not_found()
    return Response(serialize_rule(rule, scope.can_edit()), status=status.HTTP_200_OK)


def update_rule(scope, pk):
    if scope.missing:
        return _not_found()
    rule = scope.rules().filter(pk=pk).first()
    if rule is None:
        return _not_found()
    before = _scheduling_signature(rule)
    serializer = scope.serializer(scope.request.data, instance=rule)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    serializer.apply(rule)
    _save(rule, scheduling_changed=_scheduling_signature(rule) != before)
    return Response(serialize_rule(rule, can_edit=True), status=status.HTTP_200_OK)


def delete_rule(scope, pk):
    if scope.missing:
        return _not_found()
    rule = scope.rules().filter(pk=pk).first()
    if rule is None:
        return _not_found()
    rule.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


def duplicate_rule(scope, pk):
    if scope.missing:
        return _not_found()
    rule = scope.rules().filter(pk=pk).first()
    if rule is None:
        return _not_found()
    copy = AutomationRule(
        workspace=rule.workspace,
        project=rule.project,
        scope=rule.scope,
        name=f"{rule.name} (copy)"[: R.MAX_NAME_LENGTH],
        description=rule.description,
        is_enabled=False,
        project_ids=list(rule.project_ids or []),
        trigger_type=rule.trigger_type,
        trigger_config=rule.trigger_config,
        conditions=rule.conditions,
        actions=rule.actions,
        allow_automation_triggers=rule.allow_automation_triggers,
        run_as=rule.run_as,
        sort_order=scope.next_sort_order(),
    )
    _save(copy, scheduling_changed=True)
    return Response(serialize_rule(copy, can_edit=True), status=status.HTTP_201_CREATED)


def reorder_rules(scope):
    if scope.missing:
        return _not_found()
    ids = scope.request.data.get("ids") if isinstance(scope.request.data, dict) else None
    if not isinstance(ids, list):
        return Response({"ids": ["Must be a list of rule ids."]}, status=status.HTTP_400_BAD_REQUEST)
    ids = [str(i) for i in ids]
    rules = {str(rule.id): rule for rule in scope.rules()}
    if len(ids) != len(set(ids)) or set(ids) != set(rules):
        return Response({"ids": ["Send every rule of this scope exactly once."]}, status=status.HTTP_400_BAD_REQUEST)
    with transaction.atomic():
        for index, rule_id in enumerate(ids):
            AutomationRule.objects.filter(pk=rule_id).update(sort_order=(index + 1) * SORT_ORDER_STEP)
    can_edit = scope.can_edit()
    ordered = scope.rules().order_by("sort_order", "created_at")
    return Response({"results": [serialize_rule(rule, can_edit) for rule in ordered]}, status=status.HTTP_200_OK)


def list_runs(view, scope, pk=None):
    if scope.missing:
        return _not_found()
    runs = scope.runs()
    if pk is not None:
        if not scope.rules().filter(pk=pk).exists():
            return _not_found()
        runs = runs.filter(rule_id=pk)
    statuses = [s for s in (scope.request.GET.get("status") or "").split(",") if s]
    if statuses:
        if set(statuses) - RUN_STATUSES:
            return Response({"status": ["Unknown status."]}, status=status.HTTP_400_BAD_REQUEST)
        runs = runs.filter(status__in=statuses)
    return view.paginate(
        request=scope.request,
        queryset=runs,
        order_by="-created_at",
        on_results=lambda results: [serialize_run(run) for run in results],
        default_per_page=RUNS_PER_PAGE,
        max_per_page=MAX_RUNS_PER_PAGE,
    )


# --------------------------------------------------------------------------------------------------------------
# Project rules
# --------------------------------------------------------------------------------------------------------------


class ProjectAutomationRuleEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        return list_rules(_RuleScope(request, slug, project_id))

    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        return create_rule(_RuleScope(request, slug, project_id))


class ProjectAutomationRuleDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, pk):
        return get_rule(_RuleScope(request, slug, project_id), pk)

    @allow_permission([ROLE.ADMIN])
    def patch(self, request, slug, project_id, pk):
        return update_rule(_RuleScope(request, slug, project_id), pk)

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, pk):
        return delete_rule(_RuleScope(request, slug, project_id), pk)


class ProjectAutomationRuleDuplicateEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, pk):
        return duplicate_rule(_RuleScope(request, slug, project_id), pk)


class ProjectAutomationRuleReorderEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id):
        return reorder_rules(_RuleScope(request, slug, project_id))


class ProjectAutomationRunEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, pk=None):
        return list_runs(self, _RuleScope(request, slug, project_id), pk)


# --------------------------------------------------------------------------------------------------------------
# Workspace rules
# --------------------------------------------------------------------------------------------------------------


class WorkspaceAutomationRuleEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        return list_rules(_RuleScope(request, slug))

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        return create_rule(_RuleScope(request, slug))


class WorkspaceAutomationRuleDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, pk):
        return get_rule(_RuleScope(request, slug), pk)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, pk):
        return update_rule(_RuleScope(request, slug), pk)

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def delete(self, request, slug, pk):
        return delete_rule(_RuleScope(request, slug), pk)


class WorkspaceAutomationRuleDuplicateEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, pk):
        return duplicate_rule(_RuleScope(request, slug), pk)


class WorkspaceAutomationRuleReorderEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug):
        return reorder_rules(_RuleScope(request, slug))


class WorkspaceAutomationRunEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, pk=None):
        return list_runs(self, _RuleScope(request, slug), pk)


class AutomationCatalogEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        return Response(R.catalog(), status=status.HTTP_200_OK)


# --------------------------------------------------------------------------------------------------------------
# Manual runs
# --------------------------------------------------------------------------------------------------------------


def _manual_rules(request, slug, issue):
    """Enabled manual rules that apply to the work item and the user may run: project rules for project members
    (Admin / Member, checked by the endpoint), workspace rules for workspace members (Admin / Member)."""
    rules = rules_for(issue.workspace_id, issue.project_id, R.T_MANUAL)
    is_workspace_member = WorkspaceMember.objects.filter(
        workspace__slug=slug, member=request.user, is_active=True, role__gte=ROLE.MEMBER.value
    ).exists()
    return [rule for rule in rules if rule.scope == AutomationRule.SCOPE_PROJECT or is_workspace_member]


def _issue(slug, project_id, issue_id):
    return (
        Issue.issue_objects.filter(pk=issue_id, project_id=project_id, workspace__slug=slug)
        .select_related("project", "workspace")
        .first()
    )


class WorkItemManualAutomationEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, issue_id):
        issue = _issue(slug, project_id, issue_id)
        if issue is None:
            return _not_found("Work item")
        rules = _manual_rules(request, slug, issue)
        return Response(
            {"results": [{"id": str(rule.id), "name": rule.name, "scope": rule.scope} for rule in rules]},
            status=status.HTTP_200_OK,
        )


class WorkItemManualAutomationRunEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, issue_id, rule_id):
        from plane.bgtasks.automation_task import automation_dispatch

        issue = _issue(slug, project_id, issue_id)
        if issue is None:
            return _not_found("Work item")
        rule = next((rule for rule in _manual_rules(request, slug, issue) if str(rule.id) == str(rule_id)), None)
        if rule is None:
            return _not_found()
        run_id = str(uuid.uuid4())
        event = {
            "workspace_id": str(issue.workspace_id),
            "project_id": str(issue.project_id),
            "issue_id": str(issue.id),
            "triggers": [R.T_MANUAL],
            "changes": {},
            "actor_id": str(request.user.id),
            "origin": ORIGIN_USER,
            "depth": 0,
            "rule_id": None,
            "github": None,
            "url": None,
            "summary": f"Run manually by {display_name(request.user)}"[:200],
            "target_rule_id": str(rule.id),
            "run_id": run_id,
        }
        transaction.on_commit(lambda: automation_dispatch.delay(event))
        return Response({"run_id": run_id}, status=status.HTTP_202_ACCEPTED)
