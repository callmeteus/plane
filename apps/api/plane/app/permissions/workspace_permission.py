# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from functools import wraps

# Third party imports
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

# Module imports
from plane.utils.workspace_permissions import has_workspace_permission

NOT_ALLOWED_MESSAGE = "You don't have permission to perform this action in this workspace."


def require_workspace_permission(key):
    """View-method decorator: deny with 403 unless the user holds the workspace permission ``key``.

    Place it under ``allow_permission`` so the role check runs first.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            if not has_workspace_permission(request.user, kwargs["slug"], key):
                return Response({"error": NOT_ALLOWED_MESSAGE}, status=status.HTTP_403_FORBIDDEN)
            return view_func(instance, request, *args, **kwargs)

        return _wrapped_view

    return decorator


def workspace_permission_class(key):
    """DRF permission class requiring the workspace permission ``key`` (for viewsets using ``permission_classes``)."""

    class WorkspacePermissionRequired(BasePermission):
        message = NOT_ALLOWED_MESSAGE

        def has_permission(self, request, view):
            if request.user.is_anonymous:
                return False
            return has_workspace_permission(request.user, view.workspace_slug, key)

    return WorkspacePermissionRequired
