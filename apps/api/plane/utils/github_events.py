# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Extension point for GitHub development events (branch / commit / pull request) on work items.

``plane.utils.github_development`` calls :func:`on_development_event` once per work item every time a
webhook creates or updates one of its development links. It runs the project's configurable GitHub
automations (``plane.utils.github_automations``); no workflow or state transition is hardcoded here.

Arguments:

- ``workspace``: the ``Workspace`` the GitHub installation is linked to
- ``issue``: the ``Issue`` whose key was found
- ``kind``: ``"branch"``, ``"commit"`` or ``"pull_request"`` (``IssueDevelopmentLink.KIND_*``)
- ``action``: what happened. Branches: ``"created"`` / ``"deleted"`` / ``"pushed"``; commits:
  ``"pushed"``; pull requests: the GitHub ``pull_request`` action (``"opened"``, ``"edited"``,
  ``"reopened"``, ``"synchronize"``, ``"ready_for_review"``, ``"converted_to_draft"``, ``"closed"``)
  except that a merged pull request reports ``"merged"`` instead of ``"closed"``
- ``link``: the saved ``IssueDevelopmentLink`` (its ``state`` holds the current state)

Exceptions raised by a handler are logged and never stop the webhook processing.
"""

# Python imports
import logging

logger = logging.getLogger("plane.worker")


def on_development_event(workspace, issue, kind, action, link):
    """Called after a development link of ``issue`` was created or updated: runs the project's automations."""
    from plane.utils.github_automations import run_automations

    run_automations(workspace, issue, kind, action, link)


def emit_development_event(workspace, issue, kind, action, link):
    """Run :func:`on_development_event`, logging instead of raising."""
    try:
        on_development_event(workspace, issue, kind, action, link)
    except Exception:
        logger.exception("GitHub development event handler failed", extra={"kind": kind, "action": action})
