# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin API.

Instance (God Mode, instance admins): ``/api/instances/plugins/`` (list), ``/api/instances/plugins/<id>/`` (PATCH
``{is_enabled}``).

Workspace (admins write; Admin/Member read, secrets masked): ``/api/workspaces/<slug>/plugins/`` (instance-enabled
plugins with the workspace's status), ``.../plugins/<id>/`` (GET, PATCH ``{is_enabled, settings}``),
``.../plugins/<id>/test/`` (POST, admins: connection test with the saved or the unsaved form settings),
``.../plugins/<id>/options/<source>/?q=&<depends_on>=`` (Admin/Member: dynamic select options).

Project (project admins write; project Admin/Member read): ``/api/workspaces/<slug>/projects/<pid>/plugins/``
(workspace-enabled plugins with the project's link), ``.../plugins/<id>/`` (GET, PUT link settings, DELETE unlink:
imported items and the object map are kept), ``.../statuses/`` (external statuses for the mapping),
``.../sync/`` (POST: sync now), ``.../runs/`` (paginated sync runs).
"""

# Python imports
import logging

# Django imports
from django.db import IntegrityError, transaction
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.db.models import (
    ExternalObjectMap,
    InstancePlugin,
    PluginSyncRun,
    Project,
    ProjectPluginLink,
    State,
    Workspace,
    WorkspaceMember,
)
from plane.license.api.permissions import InstanceAdminPermission
from plane.plugins.base import KIND_STATUS_MAP, PluginContext, PluginError, PluginValidationError
from plane.plugins.config import (
    SettingsError,
    clean_settings,
    decrypt_settings,
    missing_required,
    public_settings,
    resolve_form_settings,
)
from plane.plugins.importer.base import DEFAULT_SYNC_INTERVAL_MINUTES, MIN_SYNC_INTERVAL_MINUTES
from plane.plugins.registry import all_plugins, get_plugin, instance_enabled_ids, is_enabled_for_instance
from plane.plugins.tasks import is_locked, sync_project_plugin

logger = logging.getLogger("plane.api")

RUNS_PER_PAGE = 20
MAX_RUNS_PER_PAGE = 100
MAX_OPTIONS = 200


def _not_found(what="Plugin"):
    return Response({"error": f"{what} not found."}, status=status.HTTP_404_NOT_FOUND)


def _plugin_error(error, http_status=status.HTTP_400_BAD_REQUEST):
    body = {"ok": False, "error": error.message, "code": error.code}
    if isinstance(error, PluginValidationError) and error.field:
        body["field"] = error.field
    return Response(body, status=http_status)


def _settings_error(error):
    return Response({"error": "Invalid settings.", "fields": error.errors}, status=status.HTTP_400_BAD_REQUEST)


# --------------------------------------------------------------------------------------------------------------
# Instance
# --------------------------------------------------------------------------------------------------------------


def serialize_instance_plugin(plugin, enabled_ids):
    return {**plugin.manifest(), "is_enabled": plugin.id in enabled_ids}


class InstancePluginEndpoint(BaseAPIView):
    permission_classes = [InstanceAdminPermission]

    def get(self, request):
        enabled = instance_enabled_ids()
        return Response([serialize_instance_plugin(p, enabled) for p in all_plugins()], status=status.HTTP_200_OK)


class InstancePluginDetailEndpoint(BaseAPIView):
    permission_classes = [InstanceAdminPermission]

    def patch(self, request, plugin_id):
        plugin = get_plugin(plugin_id)
        if plugin is None:
            return _not_found()
        is_enabled = request.data.get("is_enabled")
        if not isinstance(is_enabled, bool):
            return Response({"error": "is_enabled must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
        row = InstancePlugin.objects.filter(plugin_id=plugin_id).first()
        if row is None:
            row = InstancePlugin(plugin_id=plugin_id)
        row.is_enabled = is_enabled
        row.save()
        return Response(serialize_instance_plugin(plugin, instance_enabled_ids()), status=status.HTTP_200_OK)


# --------------------------------------------------------------------------------------------------------------
# Workspace
# --------------------------------------------------------------------------------------------------------------


def _workspace_plugin_row(workspace, plugin_id):
    from plane.db.models import WorkspacePlugin

    return WorkspacePlugin.objects.filter(workspace=workspace, plugin_id=plugin_id).first()


def serialize_workspace_plugin(plugin, row, is_admin):
    schema = plugin.get_workspace_settings_schema()
    stored = row.settings if row else {}
    values, secrets_set = public_settings(schema, stored)
    return {
        **plugin.manifest(),
        "is_enabled": bool(row and row.is_enabled),
        "is_configured": not missing_required(schema, stored),
        "settings": values,
        "secrets_set": secrets_set,
        "can_edit": is_admin,
        "updated_at": row.updated_at if row else None,
    }


def _is_workspace_admin(user, workspace):
    return WorkspaceMember.objects.filter(
        workspace=workspace, member=user, role=ROLE.ADMIN.value, is_active=True
    ).exists()


def _instance_plugin_or_404(plugin_id):
    plugin = get_plugin(plugin_id)
    if plugin is None or not is_enabled_for_instance(plugin_id):
        return None
    return plugin


class WorkspacePluginEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug):
        from plane.db.models import WorkspacePlugin

        workspace = Workspace.objects.get(slug=slug)
        enabled = instance_enabled_ids()
        rows = {r.plugin_id: r for r in WorkspacePlugin.objects.filter(workspace=workspace)}
        is_admin = _is_workspace_admin(request.user, workspace)
        return Response(
            [serialize_workspace_plugin(p, rows.get(p.id), is_admin) for p in all_plugins() if p.id in enabled],
            status=status.HTTP_200_OK,
        )


class WorkspacePluginDetailEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, plugin_id):
        plugin = _instance_plugin_or_404(plugin_id)
        if plugin is None:
            return _not_found()
        workspace = Workspace.objects.get(slug=slug)
        row = _workspace_plugin_row(workspace, plugin_id)
        return Response(
            serialize_workspace_plugin(plugin, row, _is_workspace_admin(request.user, workspace)),
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def patch(self, request, slug, plugin_id):
        from plane.db.models import WorkspacePlugin

        plugin = _instance_plugin_or_404(plugin_id)
        if plugin is None:
            return _not_found()
        workspace = Workspace.objects.get(slug=slug)
        row = _workspace_plugin_row(workspace, plugin_id) or WorkspacePlugin(workspace=workspace, plugin_id=plugin_id)
        schema = plugin.get_workspace_settings_schema()
        if "settings" in request.data:
            try:
                row.settings = clean_settings(schema, request.data.get("settings"), row.settings, partial=True)
            except SettingsError as e:
                return _settings_error(e)
        if "is_enabled" in request.data:
            is_enabled = request.data.get("is_enabled")
            if not isinstance(is_enabled, bool):
                return Response({"error": "is_enabled must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
            missing = missing_required(schema, row.settings)
            if is_enabled and missing:
                return Response(
                    {"error": "Fill in the required settings first.", "fields": {k: "Required." for k in missing}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            row.is_enabled = is_enabled
        try:
            row.save()
        except IntegrityError:
            return Response({"error": "Try again."}, status=status.HTTP_409_CONFLICT)
        return Response(serialize_workspace_plugin(plugin, row, True), status=status.HTTP_200_OK)


class WorkspacePluginTestEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def post(self, request, slug, plugin_id):
        plugin = _instance_plugin_or_404(plugin_id)
        if plugin is None:
            return _not_found()
        workspace = Workspace.objects.get(slug=slug)
        row = _workspace_plugin_row(workspace, plugin_id)
        schema = plugin.get_workspace_settings_schema()
        try:
            values = resolve_form_settings(schema, request.data.get("settings"), row.settings if row else {})
        except SettingsError as e:
            return _settings_error(e)
        missing = [f.key for f in schema if f.required and not values.get(f.key)]
        if missing:
            return Response(
                {
                    "ok": False,
                    "error": "Fill in the required settings first.",
                    "fields": {k: "Required." for k in missing},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            message = plugin.validate_workspace_settings(
                PluginContext(plugin=plugin, workspace=workspace, workspace_settings=values)
            )
        except PluginError as e:
            return _plugin_error(e)
        except Exception:
            logger.exception("Plugin connection test failed", extra={"plugin": plugin_id})
            return Response({"ok": False, "error": "The connection test failed."}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True, "message": message or ""}, status=status.HTTP_200_OK)


def _option_field(plugin, source):
    for field in plugin.get_workspace_settings_schema() + plugin.get_project_settings_schema():
        if field.options_source == source:
            return field
    return None


class WorkspacePluginOptionsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER], level="WORKSPACE")
    def get(self, request, slug, plugin_id, source):
        plugin = _instance_plugin_or_404(plugin_id)
        if plugin is None:
            return _not_found()
        field = _option_field(plugin, source)
        if field is None:
            return _not_found("Option source")
        workspace = Workspace.objects.get(slug=slug)
        row = _workspace_plugin_row(workspace, plugin_id)
        values = decrypt_settings(plugin.get_workspace_settings_schema(), row.settings if row else {})
        params = {key: request.query_params.get(key) for key in field.depends_on}
        try:
            options = plugin.list_options(
                source,
                PluginContext(plugin=plugin, workspace=workspace, workspace_settings=values, project_settings=params),
                query=(request.query_params.get("q") or "")[:200],
                params=params,
            )
        except PluginError as e:
            return _plugin_error(e)
        except Exception:
            logger.exception("Plugin options failed", extra={"plugin": plugin_id, "source": source})
            return Response({"error": "Could not load the options."}, status=status.HTTP_400_BAD_REQUEST)
        return Response([o.as_dict() for o in list(options)[:MAX_OPTIONS]], status=status.HTTP_200_OK)


# --------------------------------------------------------------------------------------------------------------
# Project
# --------------------------------------------------------------------------------------------------------------


def _workspace_enabled_plugin(slug, plugin_id):
    """The plugin when the instance and the workspace enabled it, else None."""
    from plane.db.models import WorkspacePlugin

    plugin = _instance_plugin_or_404(plugin_id)
    if plugin is None:
        return None
    if not WorkspacePlugin.objects.filter(workspace__slug=slug, plugin_id=plugin_id, is_enabled=True).exists():
        return None
    return plugin


def _project(slug, project_id):
    return Project.objects.filter(pk=project_id, workspace__slug=slug, archived_at__isnull=True).first()


def serialize_link(plugin, link):
    if link is None:
        return None
    values, secrets_set = public_settings(plugin.get_project_settings_schema(), link.settings)
    return {
        "id": str(link.id),
        "plugin_id": link.plugin_id,
        "is_enabled": link.is_enabled,
        "settings": values,
        "secrets_set": secrets_set,
        "status": link.status,
        "is_syncing": is_locked(link.id),
        "last_sync_at": link.last_sync_at,
        "last_error": link.last_error,
        "next_sync_at": link.next_sync_at,
        "sync_interval_minutes": link.sync_interval_minutes,
        "imported_count": ExternalObjectMap.objects.filter(
            project_id=link.project_id, plugin_id=link.plugin_id, kind=ExternalObjectMap.KIND_WORK_ITEM
        ).count(),
        "created_at": link.created_at,
    }


def serialize_run(run):
    return {
        "id": str(run.id),
        "trigger": run.trigger,
        "status": run.status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "created_count": run.created_count,
        "updated_count": run.updated_count,
        "skipped_count": run.skipped_count,
        "failed_count": run.failed_count,
        "errors": run.errors,
        "warnings": run.warnings,
        "details": run.details,
        "has_more": run.has_more,
    }


def _link(project, plugin_id):
    return ProjectPluginLink.objects.filter(project=project, plugin_id=plugin_id).first()


class ProjectPluginEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id):
        from plane.db.models import WorkspacePlugin

        project = _project(slug, project_id)
        if project is None:
            return _not_found("Project")
        enabled = instance_enabled_ids()
        rows = {r.plugin_id: r for r in WorkspacePlugin.objects.filter(workspace_id=project.workspace_id)}
        links = {link.plugin_id: link for link in ProjectPluginLink.objects.filter(project=project)}
        results = []
        for plugin in all_plugins():
            if plugin.id not in enabled:
                continue
            row = rows.get(plugin.id)
            results.append(
                {
                    **plugin.manifest(),
                    "workspace_enabled": bool(row and row.is_enabled),
                    "link": serialize_link(plugin, links.get(plugin.id)),
                }
            )
        return Response(results, status=status.HTTP_200_OK)


def _check_status_map(project, settings_values):
    status_map = settings_values.get("status_map") or {}
    if not status_map:
        return None
    states = {str(i) for i in State.objects.filter(project=project).values_list("id", flat=True)}
    unknown = [k for k, v in status_map.items() if str(v) not in states]
    if unknown:
        return {"status_map": "Some states don't belong to this project."}
    return None


class ProjectPluginLinkEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, plugin_id):
        plugin = get_plugin(plugin_id)
        project = _project(slug, project_id)
        if plugin is None or project is None:
            return _not_found()
        return Response(
            {**plugin.manifest(), "link": serialize_link(plugin, _link(project, plugin_id))}, status=status.HTTP_200_OK
        )

    @allow_permission([ROLE.ADMIN])
    def put(self, request, slug, project_id, plugin_id):
        plugin = _workspace_enabled_plugin(slug, plugin_id)
        project = _project(slug, project_id)
        if plugin is None or project is None:
            return _not_found()
        if not plugin.is_importer:
            return Response({"error": "This plugin can't be linked to a project."}, status=status.HTTP_400_BAD_REQUEST)
        link = _link(project, plugin_id)
        is_new = link is None
        if is_new:
            link = ProjectPluginLink(project=project, workspace_id=project.workspace_id, plugin_id=plugin_id)
        schema = plugin.get_project_settings_schema()
        try:
            values = clean_settings(schema, request.data.get("settings"), link.settings, partial=not is_new)
        except SettingsError as e:
            return _settings_error(e)
        errors = _check_status_map(project, values)
        if errors:
            return _settings_error(SettingsError(errors))
        from plane.plugins.importer.engine import plugin_context

        link.settings = values
        context = plugin_context(plugin, link)
        try:
            plugin.validate_project_settings(context)
        except PluginError as e:
            return _plugin_error(e)
        except Exception:
            logger.exception("Plugin project validation failed", extra={"plugin": plugin_id})
            return Response({"error": "Could not check the settings."}, status=status.HTTP_400_BAD_REQUEST)
        if "is_enabled" in request.data:
            if not isinstance(request.data.get("is_enabled"), bool):
                return Response({"error": "is_enabled must be true or false."}, status=status.HTTP_400_BAD_REQUEST)
            link.is_enabled = request.data["is_enabled"]
        interval = values.get("sync_interval_minutes") or DEFAULT_SYNC_INTERVAL_MINUTES
        link.sync_interval_minutes = max(int(interval), MIN_SYNC_INTERVAL_MINUTES)
        if is_new or link.next_sync_at is None:
            link.next_sync_at = timezone.now()
        try:
            with transaction.atomic():
                link.save()
        except IntegrityError:
            return Response({"error": "Try again."}, status=status.HTTP_409_CONFLICT)
        if is_new and link.is_enabled:
            link_id = str(link.id)
            transaction.on_commit(lambda: sync_project_plugin.delay(link_id, PluginSyncRun.TRIGGER_MANUAL))
        return Response(
            {**plugin.manifest(), "link": serialize_link(plugin, link)},
            status=status.HTTP_201_CREATED if is_new else status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN])
    def delete(self, request, slug, project_id, plugin_id):
        project = _project(slug, project_id)
        if project is None:
            return _not_found("Project")
        link = _link(project, plugin_id)
        if link is None:
            return _not_found("Link")
        # the imported work items and ExternalObjectMap rows stay, so linking again does not duplicate them
        link.delete(soft=False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectPluginStatusesEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, plugin_id):
        from plane.plugins.importer.engine import plugin_context

        plugin = _workspace_enabled_plugin(slug, plugin_id)
        project = _project(slug, project_id)
        if plugin is None or project is None or not plugin.is_importer:
            return _not_found()
        link = _link(project, plugin_id) or ProjectPluginLink(
            project=project, workspace_id=project.workspace_id, plugin_id=plugin_id
        )
        # unsaved non-secret values of the form (e.g. the board just picked) override the saved ones
        overrides = {
            f.key: request.query_params.get(f.key)
            for f in plugin.get_project_settings_schema()
            if f.kind not in ("secret", KIND_STATUS_MAP) and request.query_params.get(f.key)
        }
        link.settings = {**(link.settings or {}), **overrides}
        try:
            importer = plugin.get_importer(plugin_context(plugin, link))
            statuses = importer.list_statuses()
        except PluginError as e:
            return _plugin_error(e)
        except Exception:
            logger.exception("Plugin statuses failed", extra={"plugin": plugin_id})
            return Response({"error": "Could not load the statuses."}, status=status.HTTP_400_BAD_REQUEST)
        return Response([s.as_dict() for s in statuses], status=status.HTTP_200_OK)


class ProjectPluginSyncEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN])
    def post(self, request, slug, project_id, plugin_id):
        plugin = _workspace_enabled_plugin(slug, plugin_id)
        project = _project(slug, project_id)
        if plugin is None or project is None:
            return _not_found()
        link = _link(project, plugin_id)
        if link is None:
            return _not_found("Link")
        if not link.is_enabled:
            return Response({"error": "The link is paused."}, status=status.HTTP_400_BAD_REQUEST)
        if is_locked(link.id):
            return Response({"error": "A sync is already running."}, status=status.HTTP_409_CONFLICT)
        sync_project_plugin.delay(str(link.id), PluginSyncRun.TRIGGER_MANUAL)
        return Response({"queued": True}, status=status.HTTP_202_ACCEPTED)


class ProjectPluginRunsEndpoint(BaseAPIView):
    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def get(self, request, slug, project_id, plugin_id):
        project = _project(slug, project_id)
        if project is None:
            return _not_found("Project")
        try:
            page = max(int(request.query_params.get("page") or 1), 1)
            per_page = min(max(int(request.query_params.get("per_page") or RUNS_PER_PAGE), 1), MAX_RUNS_PER_PAGE)
        except ValueError:
            return Response({"error": "Invalid page."}, status=status.HTTP_400_BAD_REQUEST)
        runs = PluginSyncRun.objects.filter(project=project, plugin_id=plugin_id).order_by("-started_at")
        total = runs.count()
        start = (page - 1) * per_page
        return Response(
            {
                "results": [serialize_run(r) for r in runs[start : start + per_page]],
                "total": total,
                "page": page,
                "per_page": per_page,
            },
            status=status.HTTP_200_OK,
        )
