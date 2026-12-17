# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The import pipeline of a project link: :func:`sync_link`.

One run: ask the importer for pages of changes (``fetch_changes(cursor)``, up to :data:`MAX_BATCHES_PER_RUN`), and
for each page upsert every item, then resolve parents (two passes, so the order of items doesn't matter; parents
that are not imported yet wait in the cursor), then save the cursor. One-way: Plane changes are never pushed back,
and an imported field changed in Plane is overwritten the next time the item changes in the source.

- Idempotent: every imported object is recorded in :class:`ExternalObjectMap` (plugin, project, kind, external id →
  Plane id, with a content hash). Unchanged items are skipped; a mapped object deleted in Plane is not recreated.
- Changes go through the app's path (``IssueCreateSerializer`` + ``issue_activity`` + ``model_activity``) as the
  plugin's bot user, with ``integration`` = ``{"plugin_id", "plugin_name", "url"}`` on the activities (shown as
  "via <plugin>") and ``origin="integration"`` on the automation events. The first (full) import sends no
  notifications.
- Status → state: the link's ``status_map`` (status id or name → state id), else the state created for the status
  (``State.external_source`` = plugin id, ``external_id`` = status id), else the state with the same name, else the
  first state of the status category's group, else the project's default state (warning). Triage states are never
  picked by name or group.
- States (link option ``create_states``, default on; a link without the value counts as on; importers with
  ``list_statuses``): at the start of each run, every status of ``list_statuses()`` (in the board's order) that the
  ``status_map`` does not map gets a state: the state created for it earlier, else a non-triage state with the same
  name (adopted: its external source / id are set when empty; one imported from another source is only used by
  name), else a new state of the status category's group (``unstarted`` when unknown) with that group's color, after
  the project's last state. A state created for a status and deleted in Plane is not recreated. A same-name state
  that is triage or already belongs to another status of the plugin → the new state is named "Name (Plugin)". When
  the source renames a status (the last names are kept in the cursor, ``_status_names``), its state is renamed
  unless the new name is taken (warning). Counted as ``states_created`` / ``states_updated`` in the run details,
  with a warning listing the created states. Listing the statuses or creating a state failing is a warning: the run
  goes on with the states there are.
  Re-resolution: when a run creates states and the link already has imported work items, the cursor goes back to a
  full import (the reserved keys, e.g. ``_retry`` and ``_pending_parents``, are kept) and ``_refresh_states`` lists
  the ids of the new states. Until that full pass reaches the end (paced by :data:`MAX_BATCHES_PER_RUN` /
  ``has_more`` like any import), an item whose content did not change only gets its state re-resolved, and is moved
  only when it now resolves to one of those new states (no notification; items resolving to a state that already
  existed are left as they are); changed items are updated as usual.
- People: assignees / comment authors are matched by email to active workspace members (assignees must also be
  project members, Member role or above); the rest are left out with a warning. Work items are created by the bot;
  the reporter is written in the description footer.
- Labels are created in the project by name. Sprints become cycles. Epics become parent work items (``epic_mode``
  "parent", default) or modules ("module").
- Comments: authored by the matched member, else by the bot with an "Author (via Plugin)" heading. Not imported when
  the instance option ``import_comments`` is off.
- Attachments: downloaded and stored like uploaded attachments (``FileAsset``, issue attachment); larger than the
  instance option ``max_attachment_size_mb`` (default 25) → skipped with a warning. A type Plane does not list in
  ``ATTACHMENT_MIME_TYPES`` is stored with the type guessed from the file name, else as
  ``application/octet-stream``. Not imported when the instance option ``import_attachments`` is off.
- Inline images: the :func:`plane.plugins.importer.base.inline_image_html` placeholders of a description / comment
  are replaced by images of the editor (``image-component`` with the id of a ``FileAsset`` of entity
  ``ISSUE_DESCRIPTION`` / ``COMMENT_DESCRIPTION``, uploaded from ``inline_images``); JPEG, PNG, GIF and WebP only,
  within the size limit and when ``import_attachments`` is on, else a "[Image: name]" line (with a warning when the
  download failed). Mapped like attachments (``inline:item:<item id>:<file id>`` /
  ``inline:comment:<comment id>:<file id>``), so a re-import reuses the asset; the file is downloaded once per item
  even when it is also an attachment.
- Development (link option ``import_development``, default on, importers with ``fetch_development``): the pull
  requests, branches and commits of the items of each page become ``IssueDevelopmentLink`` rows (the "Development"
  panel), keyed like the GitHub integration's (issue, kind, repository, external id): links created by the GitHub
  integration only get their empty fields filled; links imported earlier and no longer listed are removed. A
  ``PluginError`` while reading them is a warning and stops reading them for the run.
- Members (link option ``create_members``, stored true; only a workspace admin can turn it on): the people of the
  items of each page get Plane accounts and workspace / project memberships, see
  :mod:`plane.plugins.importer.people`.
- Instance options (God Mode, ``PluginContext.instance_settings``): ``default_sync_interval_minutes`` (links without
  their own interval), ``import_comments``, ``import_attachments``, ``max_attachment_size_mb``.
- Deleted in the source (``is_deleted`` or missing from ``list_external_ids()``): archived when the link's
  ``archive_deleted`` is on.
- Failed items: the cursor of their page still moves on, so the ids are kept in the cursor (``_retry``: external id →
  failed attempts) and the next run fetches them again with ``Importer.fetch_items`` before the new changes. An item
  is dropped from it when it is imported, when the source no longer returns it, or after :data:`MAX_ITEM_ATTEMPTS`
  failed attempts (warning). Importers without ``fetch_items``: the item is imported again when it changes in the
  source (warning in the run).
- Heartbeat: ``sync_link(heartbeat=...)`` is called before every page, item, retry chunk and file download (the
  caller extends the link's lock there, see :class:`plane.plugins.tasks.SyncLock`). It raises
  :class:`SyncInterrupted` when another run of the link took over: the run stops as ``error`` and leaves the link
  to the other run.
"""

# Python imports
import hashlib
import json
import logging
import mimetypes
import re
import uuid
from datetime import date, datetime, time, timedelta
from html import escape, unescape
from io import BytesIO

# Django imports
from django.conf import settings
from django.core import serializers as django_serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.template.defaultfilters import slugify
from django.utils import timezone

# Third party imports
from crum import impersonate

# Module imports
from plane.db.models import (
    Cycle,
    CycleIssue,
    ExternalObjectMap,
    FileAsset,
    Issue,
    IssueComment,
    IssueDevelopmentLink,
    Label,
    Module,
    ModuleIssue,
    PluginSyncRun,
    ProjectPluginLink,
    ProjectMember,
    State,
    WorkspaceMember,
)
from plane.db.models.state import StateGroup
from plane.db.models.user import BotTypeEnum
from plane.plugins.base import PluginAuthError, PluginContext, PluginError
from plane.plugins.importer.base import (
    CREATE_MEMBERS,
    CREATE_STATES,
    DEFAULT_MAX_ATTACHMENT_SIZE_MB,
    DEVELOPMENT_PARTIAL,
    DEV_COMMIT,
    DEV_KINDS,
    DEV_STATES,
    EPIC_MODE_MODULE,
    IMPORT_DEVELOPMENT,
    INLINE_IMAGE_TAG,
    MIN_SYNC_INTERVAL_MINUTES,
    PRIORITIES,
    STATUS_CATEGORIES,
    ChangeBatch,
    Importer,
    attachment_max_bytes,
    instance_option_enabled,
    sync_interval_minutes,
)
from plane.utils.automation.actors import get_or_create_bot_user
from plane.utils.automation.items import snapshot

logger = logging.getLogger("plane.worker")

MAX_BATCHES_PER_RUN = 20
MAX_ERRORS = 50
MAX_WARNINGS = 50
PENDING_PARENTS = "_pending_parents"
INITIAL_DONE = "_initial_import_done"
RETRY = "_retry"
# a full pass that re-resolves the state of the items already imported (see "States" above)
REFRESH_STATES = "_refresh_states"
# {status id: name} of the source's statuses at the last run (renames)
STATUS_NAMES = "_status_names"
MAX_ITEM_ATTEMPTS = 3
RETRY_BATCH_SIZE = 100
MAX_RETRIES_PER_RUN = 200
MAX_RETRY_IDS = 1000
MAX_LISTED_IDS = 20
LABEL_COLORS = ("#3f76ff", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16")
# colors of the states created from the source's statuses, per group: the first one is the color of Plane's default
# state of the group, the next ones are used as the group gets more states
STATE_COLORS = {
    "backlog": ("#60646C", "#8B8D98", "#A1A4AB"),
    "unstarted": ("#60646C", "#3F76FF", "#6E56CF"),
    "started": ("#F59E0B", "#3F76FF", "#0EA5E9", "#8B5CF6", "#EC4899"),
    "completed": ("#46A758", "#10B981", "#0D9488"),
    "cancelled": ("#9AA4BC", "#E5484D", "#A1A4AB"),
}
FALLBACK_STATE_GROUP = "unstarted"
M = ExternalObjectMap
INLINE_IMAGE_RE = re.compile(
    rf'<{INLINE_IMAGE_TAG} data-ref="([^"<>]*)"(?: data-width="(\d{{1,5}})")?(?: data-height="(\d{{1,5}})")?>'
    rf"</{INLINE_IMAGE_TAG}>"
)
LEFTOVER_INLINE_IMAGE_RE = re.compile(rf"</?{INLINE_IMAGE_TAG}\b[^>]*>")
# The types the editor's image upload accepts (ProjectAssetEndpoint)
INLINE_IMAGE_TYPES = ("image/jpeg", "image/png", "image/gif", "image/webp")
MAX_INLINE_IMAGE_WIDTH = 640


def get_plugin_bot(workspace_id, plugin):
    """The workspace's bot user of ``plugin`` (e.g. "Jira"), created on first use; never a member."""
    return get_or_create_bot_user(f"plugin_{plugin.id}_bot_{workspace_id}", plugin.name, BotTypeEnum.INTEGRATION)


def _iso(value):
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _as_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _as_datetime(value):
    if value is None:
        return None
    if isinstance(value, str) and len(value) > 10:
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    day = _as_date(value)
    return timezone.make_aware(datetime.combine(day, time.min)) if day else None


def _hash(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, cls=DjangoJSONEncoder).encode()).hexdigest()


def item_hash(item):
    sprint = item.sprint
    return _hash(
        {
            "title": item.title,
            "key": item.key,
            "url": item.url,
            "description_html": item.description_html,
            "status": [item.status_id, item.status_name, item.status_category],
            "priority": item.priority,
            "assignees": sorted(e.lower() for e in item.assignee_emails or []),
            "reporter": [item.reporter_email, item.reporter_name],
            "labels": sorted(item.labels or []),
            "parent": item.parent_external_id,
            "epic": item.epic_external_id,
            "is_epic": item.is_epic,
            "sprint": [sprint.external_id, sprint.name, _iso(sprint.start_date), _iso(sprint.end_date)]
            if sprint
            else None,
            "start_date": _iso(item.start_date),
            "due_date": _iso(item.due_date),
        }
    )


class SyncInterrupted(Exception):
    """Raised by the heartbeat: another run of the link took over (this one stalled past its lock), so it stops."""

    def __init__(self, message):
        super().__init__(message)
        self.message = str(message)


class _Run:
    def __init__(self, link, plugin, trigger, heartbeat=None):
        self.link = link
        self.heartbeat = heartbeat
        self.plugin = plugin
        self.project = link.project
        self.workspace = link.project.workspace
        self.bot = get_plugin_bot(self.workspace.id, plugin)
        self.settings = link.settings or {}
        self.epic_mode = self.settings.get("epic_mode") or "parent"
        self.archive_deleted = bool(self.settings.get("archive_deleted"))
        self.import_development = self.settings.get(IMPORT_DEVELOPMENT) is not False
        # stored explicitly by a workspace admin (the link API never stores true for anybody else)
        self.create_members = self.settings.get(CREATE_MEMBERS) is True
        # links saved before the option existed have no value: on
        self.create_states = self.settings.get(CREATE_STATES) is not False
        self._development_off = False
        self._people_done = set()
        # bytes of the inline images of the item being imported (reused when the file is also an attachment)
        self._files = {}
        self._unlinked_assets = []
        # instance options (God Mode), set by configure() once the plugin context is known
        self.import_comments = True
        self.import_attachments = True
        self.attachment_limit = DEFAULT_MAX_ATTACHMENT_SIZE_MB * 1024 * 1024
        self.cursor = dict(link.cursor or {})
        self.initial = not self.cursor.get(INITIAL_DONE)
        self.notify = not self.initial
        # ids of the states created by an earlier run that the items already imported may move to (see "States")
        self.refresh_state_ids = _refresh_ids(self.cursor.get(REFRESH_STATES))
        self.run = PluginSyncRun.objects.create(
            link=link,
            workspace=self.workspace,
            project=self.project,
            plugin_id=plugin.id,
            trigger=trigger,
            status=PluginSyncRun.STATUS_RUNNING,
            started_at=timezone.now(),
        )
        self.errors = []
        self.warnings = []
        self._warning_set = set()
        self.details = {}
        self.counts = {"created": 0, "updated": 0, "skipped": 0, "failed": 0}
        self._states = None
        self._members = None
        self._labels = None
        self._assignable = None
        self._cycles = {}
        self._modules = {}
        self.parent_wanted = {}
        self.retry = _retry_entries(self.cursor.get(RETRY))
        self.can_fetch_items = None  # known once the importer exists
        self._failed_now = set()
        self._not_retried = []

    def beat(self):
        """Progress: let the caller extend the link's lock (raises :class:`SyncInterrupted`)."""
        if self.heartbeat is not None:
            self.heartbeat()

    def configure(self, context):
        """Apply the instance options of ``context`` (God Mode) to this run."""
        self.import_comments = instance_option_enabled(context, "import_comments")
        self.import_attachments = instance_option_enabled(context, "import_attachments")
        self.attachment_limit = attachment_max_bytes(context)

    # ------------------------------------------------------------------------------------------------------
    # Bookkeeping
    # ------------------------------------------------------------------------------------------------------

    def warn(self, message):
        if message in self._warning_set:
            return
        self._warning_set.add(message)
        if len(self.warnings) < MAX_WARNINGS:
            self.warnings.append(message)

    def error(self, external_id, message):
        self.counts["failed"] += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"external_id": external_id, "message": str(message)[:500]})

    def count(self, key, by=1):
        self.details[key] = self.details.get(key, 0) + by

    def marker(self, url=None):
        return {"plugin_id": self.plugin.id, "plugin_name": self.plugin.name, "url": url or None}

    def queue_activity(self, url=None, notification=None, **kwargs):
        from plane.bgtasks.issue_activities_task import issue_activity

        actor_id = str(self.bot.id)
        marker = self.marker(url)
        notify = self.notify if notification is None else notification
        epoch = int(timezone.now().timestamp())
        transaction.on_commit(
            lambda: issue_activity.delay(
                actor_id=actor_id, epoch=epoch, notification=notify, origin=None, integration=marker, **kwargs
            )
        )

    def queue_model_activity(self, **kwargs):
        from plane.bgtasks.webhook_task import model_activity

        actor_id = str(self.bot.id)
        slug = self.workspace.slug
        transaction.on_commit(lambda: model_activity.delay(actor_id=actor_id, slug=slug, origin=None, **kwargs))

    # ------------------------------------------------------------------------------------------------------
    # Map
    # ------------------------------------------------------------------------------------------------------

    def get_map(self, kind, external_id):
        return M.objects.filter(
            project=self.project, plugin_id=self.plugin.id, kind=kind, external_id=str(external_id)
        ).first()

    def set_map(self, kind, external_id, object_id, mapping=None, **fields):
        if mapping is None:
            mapping = M(
                workspace=self.workspace,
                project=self.project,
                plugin_id=self.plugin.id,
                kind=kind,
                external_id=str(external_id)[:255],
                object_id=object_id,
            )
        mapping.object_id = object_id
        for key, value in fields.items():
            setattr(mapping, key, value)
        if mapping._state.adding:
            mapping.save(created_by_id=self.bot.id)
        else:
            mapping.save(disable_auto_set_user=True)
        return mapping

    def mapped_issue(self, external_id):
        if not external_id:
            return None
        mapping = self.get_map(M.KIND_WORK_ITEM, external_id)
        if mapping is None:
            return None
        return Issue.objects.filter(pk=mapping.object_id, project=self.project).first()

    # ------------------------------------------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------------------------------------------

    @property
    def states(self):
        """The project's states a work item can be put in (not deleted, not triage), in order."""
        if self._states is None:
            self._states = list(State.objects.filter(project=self.project).exclude(is_triage=True).order_by("sequence"))
        return self._states

    def resolve_state(self, item):
        status_map = self.settings.get("status_map") or {}
        by_id = {str(s.id): s for s in self.states}
        target = status_map.get(item.status_id) if item.status_id else None
        if not target and item.status_name:
            target = status_map.get(item.status_name)
        if target and str(target) in by_id:
            return by_id[str(target)]
        status_id = str(item.status_id or "")
        if status_id:
            for state in self.states:
                if state.external_source == self.plugin.id and state.external_id == status_id:
                    return state
        name = (item.status_name or "").strip().lower()
        if name:
            for state in self.states:
                if state.name.strip().lower() == name:
                    return state
        label = item.status_name or item.status_id
        if item.status_category in STATUS_CATEGORIES:
            group = [s for s in self.states if s.group == item.status_category]
            if group:
                return sorted(group, key=lambda s: (not s.default, s.sequence))[0]
        default = next((s for s in self.states if s.default), self.states[0] if self.states else None)
        if label and default is not None:
            self.warn(f'Status "{label}" is not mapped; "{default.name}" was used.')
        return default

    # ------------------------------------------------------------------------------------------------------
    # States from the source's statuses
    # ------------------------------------------------------------------------------------------------------

    def ensure_states(self, importer):
        """Create, adopt and rename the states of the source's statuses (link option ``create_states``, see "States"
        in the module docstring). A failure is a warning: the run goes on with the states there are."""
        if not self.create_states or not supports_list_statuses(importer):
            return
        self.beat()
        try:
            statuses = list(importer.list_statuses() or [])
        except Exception as e:  # noqa: BLE001 - the states are a bonus: the import goes on
            logger.warning("Plugin status listing failed: %s", e)
            self.warn(f"Could not read the statuses of {self.plugin.name} to create the states: {_error_message(e)}")
            return
        known = self.cursor.get(STATUS_NAMES)
        known = {str(k): str(v) for k, v in known.items()} if isinstance(known, dict) else {}
        status_map = self.settings.get("status_map") or {}
        # every state of the project (triage and deleted ones too: names are unique, deleted ones are not recreated)
        rows = list(State.all_state_objects.filter(project=self.project))
        names, created, updated = {}, [], 0
        for status in statuses:
            external_id = str(getattr(status, "external_id", "") or "").strip()[:255]
            name = str(getattr(status, "name", "") or "").strip()[:255]
            if not external_id or not name or external_id in names:
                continue
            names[external_id] = name
            try:
                with transaction.atomic():
                    outcome = self.ensure_state(status, external_id, name, known.get(external_id), status_map, rows)
            except Exception as e:  # noqa: BLE001 - e.g. a state created meanwhile with the same name
                logger.warning("Plugin state creation for %s failed: %s", external_id, e)
                self.warn(f'Could not create the state of the status "{name}": {_error_message(e)}')
                continue
            if isinstance(outcome, State):
                created.append(outcome)
            elif outcome:
                updated += 1
        if names:
            self.cursor[STATUS_NAMES] = {**known, **names}
        if updated:
            self.count("states_updated", updated)
            self._states = None
        if created:
            self.count("states_created", len(created))
            self.warn(
                f"Created {len(created)} state(s) from the statuses of {self.plugin.name}: "
                f"{_id_list(s.name for s in created)}."
            )
            self._states = None
            if M.objects.filter(project=self.project, plugin_id=self.plugin.id, kind=M.KIND_WORK_ITEM).exists():
                self.start_state_refresh([str(s.id) for s in created])
        ProjectPluginLink.objects.filter(pk=self.link.pk).update(cursor=self.cursor)

    def ensure_state(self, status, external_id, name, previous_name, status_map, rows):
        """The state of one status: the new :class:`State`, True when an existing state was adopted or renamed, else
        None. ``rows``: every state of the project (a created state is added to it)."""
        live = [s for s in rows if s.deleted_at is None]
        usable = {str(s.id) for s in live if not _is_triage(s)}
        target = status_map.get(str(status.external_id)) or status_map.get(status.name)
        if target and str(target) in usable:
            return None
        own = [s for s in rows if s.external_source == self.plugin.id and s.external_id == external_id]
        mine = next((s for s in own if s.deleted_at is None), None)
        if mine is None and own:
            # created for the status and deleted in Plane: not recreated
            return None
        if mine is not None:
            if previous_name is not None and previous_name != name and mine.name != name:
                return self.rename_state(mine, previous_name, name, live)
            return None
        same = next((s for s in live if not _is_triage(s) and s.name.strip().lower() == name.lower()), None)
        if same is not None:
            if same.external_source and same.external_source != self.plugin.id:
                # imported from another source: used by name, left as it is
                return None
            if not (same.external_source == self.plugin.id and same.external_id):
                State.all_state_objects.filter(pk=same.pk).update(
                    external_source=self.plugin.id, external_id=external_id, updated_by=self.bot
                )
                same.external_source, same.external_id = self.plugin.id, external_id
                return True
            # the state of another status of the same name: this one gets its own state, named after the plugin
        taken = {s.name.strip().lower() for s in live}
        state_name = name
        if state_name.lower() in taken:
            state_name = f"{name[:240]} ({self.plugin.name})"[:255]
            if state_name.lower() in taken:
                self.warn(f'The status "{name}" has no state of its own: the name "{state_name}" is taken.')
                return None
        group = status.category if status.category in STATUS_CATEGORIES else FALLBACK_STATE_GROUP
        colors = STATE_COLORS[group]
        state = State(
            name=state_name,
            project=self.project,
            workspace=self.workspace,
            group=group,
            color=colors[sum(1 for s in live if s.group == group) % len(colors)],
            external_source=self.plugin.id,
            external_id=external_id,
        )
        # State.save puts it after the project's last state
        state.save(created_by_id=self.bot.id)
        rows.append(state)
        return state

    def rename_state(self, state, previous_name, name, live):
        """The source renamed the status of ``state``: rename it, unless another state has the name (warning)."""
        if any(s.pk != state.pk and s.name.strip().lower() == name.lower() for s in live):
            self.warn(
                f'The status "{previous_name}" was renamed to "{name}" in {self.plugin.name}, but another state has '
                f'that name: the state "{state.name}" was not renamed.'
            )
            return None
        State.all_state_objects.filter(pk=state.pk).update(
            name=name, slug=slugify(name), updated_by=self.bot, updated_at=timezone.now()
        )
        state.name = name
        return True

    def start_state_refresh(self, state_ids):
        """Go back to a full import so the items already imported can move to the states just created (``state_ids``).
        The reserved keys of the cursor (retries, pending parents, ...) are kept."""
        self.refresh_state_ids = list(dict.fromkeys([*self.refresh_state_ids, *state_ids]))
        self.cursor = {k: v for k, v in self.cursor.items() if k.startswith("_")}
        self.cursor[REFRESH_STATES] = self.refresh_state_ids
        self.warn(
            "The work items imported earlier are read again from the source to move them to the new states; "
            "this can take a few syncs."
        )

    def refresh_state(self, issue, item):
        """During a state refresh: move an unchanged work item to the state it resolves to now, when it is one of the
        states created for the refresh (no notification). True when it moved."""
        state = self.resolve_state(item)
        if state is None or state.id == issue.state_id or str(state.id) not in self.refresh_state_ids:
            return False
        moved = self.update_issue(issue, {"state_id": str(state.id)}, item.url, notification=False)
        if moved:
            self.count("states_reresolved")
        return moved

    @property
    def members(self):
        """{email (lowercase): user id} of active, non-bot workspace members."""
        if self._members is None:
            rows = WorkspaceMember.objects.filter(
                workspace=self.workspace, is_active=True, member__is_bot=False, member__is_active=True
            ).values_list("member__email", "member_id")
            self._members = {email.lower(): member_id for email, member_id in rows if email}
        return self._members

    def match_user(self, email, what="User"):
        if not email:
            return None
        user_id = self.members.get(email.strip().lower())
        if user_id is None:
            self.warn(f"{what} {email} is not a member of this workspace.")
        return user_id

    @property
    def assignable(self):
        """Ids (str) of the users that can be assigned in the project (active members, role Member or above)."""
        if self._assignable is None:
            self._assignable = {
                str(i)
                for i in ProjectMember.objects.filter(
                    project=self.project, is_active=True, role__gte=15, member__is_bot=False
                ).values_list("member_id", flat=True)
            }
        return self._assignable

    @property
    def labels(self):
        if self._labels is None:
            self._labels = {
                label.name.strip().lower(): label.id for label in Label.objects.filter(project=self.project)
            }
        return self._labels

    def label_ids(self, names):
        ids = []
        for raw in names or []:
            name = str(raw).strip()[:255]
            if not name:
                continue
            label_id = self.labels.get(name.lower())
            if label_id is None:
                label = Label(
                    name=name,
                    project=self.project,
                    workspace=self.workspace,
                    color=LABEL_COLORS[len(self.labels) % len(LABEL_COLORS)],
                    external_source=self.plugin.id,
                    external_id=name,
                )
                label.save(created_by_id=self.bot.id)
                label_id = label.id
                self.labels[name.lower()] = label_id
                self.set_map(M.KIND_LABEL, name.lower(), label_id)
                self.count("labels_created")
            ids.append(str(label_id))
        return sorted(set(ids))

    # ------------------------------------------------------------------------------------------------------
    # Work items
    # ------------------------------------------------------------------------------------------------------

    def description(self, item):
        body = item.description_html or ""
        parts = [f"Imported from {escape(self.plugin.name)}"]
        if item.key or item.url:
            label = escape(item.key or item.url)
            parts[0] += f' <a href="{escape(item.url, quote=True)}">{label}</a>' if item.url else f" {label}"
        if item.reporter_name or item.reporter_email:
            parts.append(f"Reporter: {escape(item.reporter_name or item.reporter_email)}")
        footer = f"<p><em>{' · '.join(parts)}</em></p>"
        return f"{body}{footer}" if body else footer

    def item_data(self, item, issue=None):
        """The fields of the work item. Inline images of the description are uploaded here; without ``issue`` (a new
        work item) their assets wait in ``self._unlinked_assets`` for :meth:`link_assets`."""
        description, assets = self.inline_images(
            self.description(item),
            item.inline_images,
            f"inline:item:{item.external_id}",
            item.key or item.external_id,
            FileAsset.EntityTypeContext.ISSUE_DESCRIPTION,
            issue_id=issue.id if issue is not None else None,
        )
        self._unlinked_assets = assets if issue is None else []
        data = {
            "name": (item.title or item.key or item.external_id)[:255],
            "description_html": description,
            "priority": item.priority if item.priority in PRIORITIES else "none",
            "start_date": _iso(_as_date(item.start_date)),
            "target_date": _iso(_as_date(item.due_date)),
            "label_ids": self.label_ids(item.labels),
        }
        if data["start_date"] and data["target_date"] and data["start_date"] > data["target_date"]:
            data["start_date"] = None
            self.warn(f"{item.key or item.external_id}: the start date is after the due date and was left out.")
        state = self.resolve_state(item)
        if state is not None:
            data["state_id"] = str(state.id)
        assignees = []
        for email in item.assignee_emails or []:
            user_id = self.match_user(email, "Assignee")
            if user_id is None:
                continue
            if str(user_id) not in self.assignable:
                self.warn(f"Assignee {email} is not a member of this project.")
                continue
            assignees.append(str(user_id))
        data["assignee_ids"] = sorted(set(assignees))
        return data

    def create_issue(self, item, data):
        from plane.app.serializers import IssueCreateSerializer

        serializer = IssueCreateSerializer(
            data=data,
            context={
                "project_id": self.project.id,
                "workspace_id": self.workspace.id,
                "default_assignee_id": None,
            },
        )
        serializer.is_valid(raise_exception=True)
        with impersonate(self.bot):
            issue = serializer.save()
        Issue.objects.filter(pk=issue.pk).update(
            external_source=self.plugin.id, external_id=str(item.external_id)[:255]
        )
        self.queue_activity(
            url=item.url,
            type="issue.activity.created",
            requested_data=json.dumps(data, cls=DjangoJSONEncoder),
            issue_id=str(issue.id),
            project_id=str(self.project.id),
            current_instance=None,
        )
        self.queue_model_activity(
            model_name="issue", model_id=str(issue.id), requested_data=data, current_instance=None
        )
        return issue

    def update_issue(self, issue, data, url=None, notification=None):
        """Apply the fields of ``data`` that differ from the work item. Returns True when something changed.
        ``notification``: None = notify unless this is the first import."""
        from plane.app.serializers import IssueCreateSerializer

        current = snapshot(issue)
        changed = {}
        for key, value in data.items():
            now = current.get(key) if key != "description_html" else issue.description_html
            if key in ("assignee_ids", "label_ids"):
                if sorted(now or []) != sorted(value or []):
                    changed[key] = value
            elif now != value:
                changed[key] = value
        if not changed:
            return False
        current_instance = json.dumps(current, cls=DjangoJSONEncoder)
        serializer = IssueCreateSerializer(issue, data=changed, partial=True, context={"project_id": issue.project_id})
        serializer.is_valid(raise_exception=True)
        with impersonate(self.bot):
            serializer.save()
        if "description_html" in changed:
            # the editor loads description_binary first: drop it so the new HTML is shown
            Issue.objects.filter(pk=issue.pk).update(description_binary=None)
        self.queue_activity(
            url=url,
            notification=notification,
            type="issue.activity.updated",
            requested_data=json.dumps(changed, cls=DjangoJSONEncoder),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=current_instance,
        )
        self.queue_model_activity(
            model_name="issue", model_id=str(issue.id), requested_data=changed, current_instance=current_instance
        )
        return True

    def archive_issue(self, issue, url=None):
        if issue.archived_at is not None:
            return False
        from plane.app.serializers import IssueSerializer

        current_instance = json.dumps(IssueSerializer(issue).data, cls=DjangoJSONEncoder)
        today = timezone.now().date()
        Issue.objects.filter(pk=issue.pk).update(archived_at=today, updated_by=self.bot, updated_at=timezone.now())
        self.queue_activity(
            url=url,
            type="issue.activity.updated",
            requested_data=json.dumps({"archived_at": str(today), "automation": False}),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=current_instance,
        )
        self.count("archived")
        return True

    # ------------------------------------------------------------------------------------------------------
    # Cycles and modules
    # ------------------------------------------------------------------------------------------------------

    def cycle_for(self, sprint):
        key = str(sprint.external_id)
        if key in self._cycles:
            return self._cycles[key]
        mapping = self.get_map(M.KIND_CYCLE, key)
        cycle = Cycle.objects.filter(pk=mapping.object_id, project=self.project).first() if mapping else None
        if mapping is not None and cycle is None:
            # deleted in Plane: don't recreate
            self._cycles[key] = None
            return None
        start = _as_datetime(sprint.start_date)
        end = _as_datetime(sprint.end_date)
        if not (start and end) or start > end:
            start = end = None
        name = (sprint.name or key)[:255]
        if cycle is None:
            cycle = Cycle(
                name=name,
                project=self.project,
                workspace=self.workspace,
                start_date=start,
                end_date=end,
                owned_by=self.bot,
                external_source=self.plugin.id,
                external_id=key,
            )
            cycle.save(created_by_id=self.bot.id)
            self.set_map(M.KIND_CYCLE, key, cycle.id, external_key=name[:255])
            self.count("cycles_created")
        elif (cycle.name, cycle.start_date, cycle.end_date) != (name, start, end):
            Cycle.objects.filter(pk=cycle.pk).update(name=name, start_date=start, end_date=end, updated_by=self.bot)
            self.count("cycles_updated")
        self._cycles[key] = cycle
        return cycle

    def set_cycle(self, issue, sprint):
        existing = CycleIssue.objects.filter(issue_id=issue.id, project_id=issue.project_id).first()
        if sprint is None:
            if existing is None:
                return
            imported = M.objects.filter(
                project=self.project, plugin_id=self.plugin.id, kind=M.KIND_CYCLE, object_id=existing.cycle_id
            ).exists()
            if not imported:
                return
            cycle_id = existing.cycle_id
            existing.delete()
            self.queue_activity(
                type="cycle.activity.deleted",
                requested_data=json.dumps({"cycle_id": str(cycle_id), "issues": [str(issue.id)]}),
                issue_id=str(issue.id),
                project_id=str(issue.project_id),
                current_instance=None,
            )
            return
        cycle = self.cycle_for(sprint)
        if cycle is None or (existing is not None and existing.cycle_id == cycle.id):
            return
        updated, created = [], []
        if existing is not None:
            updated.append(
                {"old_cycle_id": str(existing.cycle_id), "new_cycle_id": str(cycle.id), "issue_id": str(issue.id)}
            )
            CycleIssue.objects.filter(pk=existing.pk).update(
                cycle_id=cycle.id, updated_by=self.bot, updated_at=timezone.now()
            )
        else:
            created = CycleIssue.objects.bulk_create(
                [
                    CycleIssue(
                        project_id=issue.project_id,
                        workspace_id=issue.workspace_id,
                        created_by_id=self.bot.id,
                        updated_by_id=self.bot.id,
                        cycle_id=cycle.id,
                        issue_id=issue.id,
                    )
                ]
            )
        self.queue_activity(
            type="cycle.activity.created",
            requested_data=json.dumps({"cycles_list": [str(issue.id)]}),
            issue_id=None,
            project_id=str(issue.project_id),
            current_instance=json.dumps(
                {
                    "updated_cycle_issues": updated,
                    "created_cycle_issues": django_serializers.serialize("json", created),
                }
            ),
        )

    def upsert_module(self, item):
        key = str(item.external_id)
        mapping = self.get_map(M.KIND_MODULE, key)
        module = Module.objects.filter(pk=mapping.object_id, project=self.project).first() if mapping else None
        if mapping is not None and module is None:
            return None
        content = item_hash(item)
        name = (item.title or item.key or key)[:255]
        start, target = _as_date(item.start_date), _as_date(item.due_date)
        if start and target and start > target:
            start = None
        if module is None:
            if Module.objects.filter(project=self.project, name=name).exists():
                name = f"{name[:240]} ({item.key or key})"[:255]
            module = Module(
                name=name,
                project=self.project,
                workspace=self.workspace,
                description=item.key or "",
                start_date=start,
                target_date=target,
            )
            module.save(created_by_id=self.bot.id)
            self.set_map(
                M.KIND_MODULE,
                key,
                module.id,
                external_key=item.key[:255],
                external_url=item.url[:1000],
                content_hash=content,
                external_updated_at=_as_datetime(item.updated_at),
            )
            self.count("modules_created")
        elif mapping.content_hash != content:
            if (
                name != module.name
                and Module.objects.filter(project=self.project, name=name).exclude(pk=module.pk).exists()
            ):
                name = module.name
            Module.objects.filter(pk=module.pk).update(
                name=name, start_date=start, target_date=target, updated_by=self.bot
            )
            self.set_map(
                M.KIND_MODULE,
                key,
                module.id,
                mapping,
                content_hash=content,
                external_updated_at=_as_datetime(item.updated_at),
            )
            self.count("modules_updated")
        self._modules[key] = module
        return module

    def set_epic_module(self, issue, epic_external_id):
        if not epic_external_id:
            return
        mapping = self.get_map(M.KIND_MODULE, epic_external_id)
        if mapping is None:
            return
        if ModuleIssue.objects.filter(issue_id=issue.id, module_id=mapping.object_id).exists():
            return
        if not Module.objects.filter(pk=mapping.object_id, project=self.project).exists():
            return
        ModuleIssue.objects.bulk_create(
            [
                ModuleIssue(
                    issue_id=issue.id,
                    module_id=mapping.object_id,
                    project_id=issue.project_id,
                    workspace_id=issue.workspace_id,
                    created_by_id=self.bot.id,
                    updated_by_id=self.bot.id,
                )
            ],
            ignore_conflicts=True,
        )
        self.queue_activity(
            type="module.activity.created",
            requested_data=json.dumps({"module_id": str(mapping.object_id)}),
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=None,
        )

    # ------------------------------------------------------------------------------------------------------
    # Files: attachments and inline images
    # ------------------------------------------------------------------------------------------------------

    def download_file(self, attachment, label, keep=False):
        """The bytes of ``attachment`` (None, with a warning, when too large or the download failed). ``keep``: kept
        for the rest of the item (an inline image that is also an attachment is downloaded once)."""
        key = str(attachment.external_id)
        if key in self._files:
            return self._files[key]
        limit = self.attachment_limit
        name = attachment.filename or key
        too_large = f"{label}: {name} is larger than {limit // (1024 * 1024)} MB, skipped."
        if attachment.size and attachment.size > limit:
            self.warn(too_large)
            return None
        if attachment.download is None:
            return None
        self.beat()
        try:
            content = attachment.download()
        except PluginAuthError:
            raise
        except PluginError as e:
            self.warn(f"{label}: {name} could not be downloaded ({e.message}).")
            return None
        if hasattr(content, "read"):
            content = content.read()
        if content is None or len(content) > limit:
            self.warn(too_large)
            return None
        if keep:
            self._files[key] = content
        return content

    def upload_file(self, content, name, mime, label):
        """Store ``content`` (S3); returns ``(asset key, safe name)`` or None (warning)."""
        from plane.settings.storage import S3Storage
        from plane.utils.path_validator import sanitize_filename

        safe_name = sanitize_filename(name) or "unnamed"
        asset_key = f"{self.workspace.id}/{uuid.uuid4().hex}-{safe_name}"
        if not S3Storage().upload_file(BytesIO(content), asset_key, content_type=mime):
            self.warn(f"{label}: {safe_name} could not be stored.")
            return None
        return asset_key, safe_name

    def inline_images(self, html, images, scope, label, entity_type, issue_id=None, comment_id=None):
        """``html`` with its inline image placeholders replaced (see the module docstring), and the ids of the assets
        created for it."""
        if not html or INLINE_IMAGE_TAG not in html:
            return html, []
        by_ref = {str(a.external_id): a for a in images or [] if a is not None}
        created = []

        def replace(match):
            ref = unescape(match.group(1))
            attachment = by_ref.get(ref)
            asset_id = None
            if attachment is not None:
                asset_id = self.inline_asset(
                    attachment, f"{scope}:{ref}"[:255], label, entity_type, issue_id, comment_id, created
                )
            if asset_id is None:
                name = (attachment.filename if attachment is not None else "") or "image"
                return f"<p><em>[{escape(f'Image: {name}')}]</em></p>"
            return _image_component(asset_id, match.group(2), match.group(3))

        html = INLINE_IMAGE_RE.sub(replace, html)
        return LEFTOVER_INLINE_IMAGE_RE.sub("", html), created

    def inline_asset(self, attachment, key, label, entity_type, issue_id, comment_id, created):
        """The id of the description / comment image of ``attachment`` (uploaded once, then reused); None when it
        can't be imported."""
        mapping = self.get_map(M.KIND_ATTACHMENT, key)
        if mapping is not None:
            # deleted in Plane: not recreated
            asset = FileAsset.objects.filter(pk=mapping.object_id, is_deleted=False).only("id").first()
            return asset.id if asset is not None else None
        if not self.import_attachments:
            return None
        name = attachment.filename or str(attachment.external_id)
        mime = image_type(attachment.mime_type, name)
        if mime is None:
            # not an image the editor shows (e.g. SVG, TIFF): it stays an attachment
            return None
        content = self.download_file(attachment, label, keep=True)
        if content is None:
            return None
        stored = self.upload_file(content, name, mime, label)
        if stored is None:
            return None
        asset_key, safe_name = stored
        asset = FileAsset(
            attributes={"name": safe_name, "type": mime, "size": len(content)},
            asset=asset_key,
            size=len(content),
            workspace_id=self.workspace.id,
            project_id=self.project.id,
            issue_id=issue_id,
            comment_id=comment_id,
            entity_type=entity_type,
            is_uploaded=True,
            external_source=self.plugin.id,
            external_id=str(attachment.external_id)[:255],
        )
        asset.save(created_by_id=self.bot.id)
        self.set_map(M.KIND_ATTACHMENT, key, asset.id)
        created.append(asset.id)
        self.count("inline_images_created")
        return asset.id

    def link_assets(self, asset_ids, **fields):
        """Attach the inline images uploaded before their work item / comment existed."""
        if asset_ids:
            FileAsset.objects.filter(pk__in=asset_ids).update(**fields)

    # ------------------------------------------------------------------------------------------------------
    # Comments and attachments
    # ------------------------------------------------------------------------------------------------------

    def comment_html(self, comment, author_id):
        body = comment.body_html or "<p></p>"
        if author_id is not None:
            return body
        author = escape(comment.author_name or comment.author_email or "Unknown")
        return f"<p><strong>{author}</strong> (via {escape(self.plugin.name)}):</p>{body}"

    def upsert_comments(self, issue, item, importer):
        comments = item.comments if item.comments is not None else importer.fetch_comments(item)
        for comment in comments or []:
            key = str(comment.external_id)
            author_id = self.match_user(comment.author_email, "Comment author") if comment.author_email else None
            html = self.comment_html(comment, author_id)
            content = _hash({"html": html, "author": str(author_id)})
            mapping = self.get_map(M.KIND_COMMENT, key)
            if mapping is not None:
                if mapping.content_hash == content:
                    continue
                existing = IssueComment.objects.filter(pk=mapping.object_id, issue_id=issue.id).first()
                if existing is None:
                    continue
                current_instance = json.dumps(
                    {"id": str(existing.id), "comment_html": existing.comment_html}, cls=DjangoJSONEncoder
                )
                html, _ = self.inline_images(
                    html,
                    getattr(comment, "inline_images", None),
                    f"inline:comment:{key}",
                    item.key or item.external_id,
                    FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
                    comment_id=existing.id,
                )
                existing.comment_html = html
                existing.edited_at = timezone.now()
                existing.save(disable_auto_set_user=True)
                self.set_map(M.KIND_COMMENT, key, existing.id, mapping, content_hash=content)
                self.queue_activity(
                    url=item.url,
                    type="comment.activity.updated",
                    requested_data=json.dumps({"comment_html": html}),
                    issue_id=str(issue.id),
                    project_id=str(issue.project_id),
                    current_instance=current_instance,
                )
                self.count("comments_updated")
                continue
            actor_id = author_id or self.bot.id
            html, assets = self.inline_images(
                html,
                getattr(comment, "inline_images", None),
                f"inline:comment:{key}",
                item.key or item.external_id,
                FileAsset.EntityTypeContext.COMMENT_DESCRIPTION,
            )
            new = IssueComment(
                issue_id=issue.id,
                project_id=issue.project_id,
                workspace_id=issue.workspace_id,
                comment_html=html,
                actor_id=actor_id,
                external_source=self.plugin.id,
                external_id=key[:255],
            )
            new.save(created_by_id=actor_id)
            self.link_assets(assets, comment_id=new.id)
            if comment.created_at:
                IssueComment.objects.filter(pk=new.pk).update(created_at=_as_datetime(comment.created_at))
            self.set_map(M.KIND_COMMENT, key, new.id, content_hash=content)
            from plane.app.serializers import IssueCommentSerializer

            self.queue_activity(
                url=item.url,
                type="comment.activity.created",
                requested_data=json.dumps(IssueCommentSerializer(new).data, cls=DjangoJSONEncoder),
                issue_id=str(issue.id),
                project_id=str(issue.project_id),
                current_instance=None,
            )
            self.count("comments_created")

    def upsert_attachments(self, issue, item, importer):
        attachments = item.attachments if item.attachments is not None else importer.fetch_attachments(item)
        label = item.key or item.external_id
        for attachment in attachments or []:
            key = str(attachment.external_id)
            if self.get_map(M.KIND_ATTACHMENT, key) is not None:
                continue
            name = attachment.filename or key
            mime = attachment_type(attachment.mime_type, name)
            if mime is None:
                self.warn(f"{label}: {name} has a file type Plane does not accept.")
                self.count("attachments_skipped")
                continue
            if attachment.download is None:
                continue
            content = self.download_file(attachment, label)
            if content is None:
                self.count("attachments_skipped")
                continue
            self.store_attachment(issue, item, attachment, name, mime, content)

    def store_attachment(self, issue, item, attachment, name, mime, content):
        from plane.app.serializers import IssueAttachmentSerializer

        stored = self.upload_file(content, name, mime, item.key or item.external_id)
        if stored is None:
            self.count("attachments_skipped")
            return
        asset_key, safe_name = stored
        asset = FileAsset(
            attributes={"name": safe_name, "type": mime, "size": len(content)},
            asset=asset_key,
            size=len(content),
            workspace_id=self.workspace.id,
            project_id=issue.project_id,
            issue_id=issue.id,
            entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
            is_uploaded=True,
            external_source=self.plugin.id,
            external_id=str(attachment.external_id)[:255],
        )
        asset.save(created_by_id=self.bot.id)
        self.set_map(M.KIND_ATTACHMENT, attachment.external_id, asset.id)
        self.queue_activity(
            url=item.url,
            type="attachment.activity.created",
            requested_data=None,
            issue_id=str(issue.id),
            project_id=str(issue.project_id),
            current_instance=json.dumps(IssueAttachmentSerializer(asset).data, cls=DjangoJSONEncoder),
        )
        self.count("attachments_created")

    # ------------------------------------------------------------------------------------------------------
    # Development (pull requests, branches, commits)
    # ------------------------------------------------------------------------------------------------------

    def fetch_development(self, item, importer):
        """The development links of ``item`` (None when not supported, switched off or unreadable)."""
        if not self.import_development or self._development_off:
            return None
        if item.development is not None:
            return item.development
        try:
            links = importer.fetch_development(item)
        except NotImplementedError:
            links = None
        except PluginError as e:
            if e.code == DEVELOPMENT_PARTIAL:
                # this item only (e.g. one of its code hosts didn't answer): its links stay as they are
                self.warn(
                    f"{item.key or item.external_id}: some pull requests, branches or commits could not be read "
                    f"({e.message})."
                )
                return None
            # e.g. no development tools on the site, or the account can't see them: don't ask again in this run
            self._development_off = True
            self.warn(
                f"Pull requests, branches and commits could not be read from {self.plugin.name} ({e.message}); "
                "they are not imported in this run."
            )
            return None
        if links is None:
            # not supported by the importer
            self._development_off = True
        return links

    def upsert_development(self, issue, item, importer):
        links = self.fetch_development(item, importer)
        if links is None:
            return
        listed = set()
        for link in links:
            values = _development_values(link)
            if values is None:
                continue
            key = (values.pop("kind"), values.pop("repository_full_name"), values.pop("external_id"))
            if key in listed:
                continue
            listed.add(key)
            metadata = {
                **(link.metadata if isinstance(link.metadata, dict) else {}),
                "source": self.plugin.id,
                "provider": str(link.provider or "")[:64],
            }
            lookup = {"issue": issue, "kind": key[0], "repository_full_name": key[1], "external_id": key[2]}
            existing = IssueDevelopmentLink.objects.filter(**lookup).first()
            if existing is None:
                new = IssueDevelopmentLink(
                    **lookup, project_id=issue.project_id, workspace_id=issue.workspace_id, metadata=metadata, **values
                )
                try:
                    with transaction.atomic():
                        new.save(created_by_id=self.bot.id)
                except IntegrityError:
                    continue
                self.count("development_links_created")
                continue
            changed = False
            if self.owns_development_link(existing):
                for name, value in values.items():
                    if getattr(existing, name) != value:
                        setattr(existing, name, value)
                        changed = True
                merged = {**(existing.metadata or {}), **metadata}
            else:
                # created by the GitHub integration (fresher): only fill what it lacks
                for name, value in values.items():
                    if value and not getattr(existing, name):
                        setattr(existing, name, value)
                        changed = True
                found_in = sorted({*((existing.metadata or {}).get("also_in") or []), self.plugin.id})
                merged = {**(existing.metadata or {}), "also_in": found_in}
            if merged != (existing.metadata or {}):
                existing.metadata = merged
                changed = True
            if changed:
                existing.save(disable_auto_set_user=True)
                self.count("development_links_updated")
        # links imported earlier that the source no longer lists
        stale = [
            link.pk
            for link in IssueDevelopmentLink.objects.filter(
                issue=issue, metadata__source=self.plugin.id, repository__isnull=True
            )
            if (link.kind, link.repository_full_name, link.external_id) not in listed
        ]
        if stale:
            IssueDevelopmentLink.objects.filter(pk__in=stale).delete()
            self.count("development_links_removed", len(stale))

    def owns_development_link(self, link):
        """Imported by this plugin (and not also found by the GitHub integration, which sets the repository)."""
        return (link.metadata or {}).get("source") == self.plugin.id and link.repository_id is None

    # ------------------------------------------------------------------------------------------------------
    # People
    # ------------------------------------------------------------------------------------------------------

    def ensure_people(self, items):
        """Plane users and memberships for the people of ``items`` (link option ``create_members``)."""
        if not self.create_members:
            return
        from plane.plugins.importer.people import ensure_members, usable_email

        people = []
        for item in items:
            for person in getattr(item, "people", None) or []:
                email = usable_email(getattr(person, "email", ""))
                if email and email not in self._people_done:
                    self._people_done.add(email)
                    people.append(person)
        if not people:
            return
        try:
            with transaction.atomic():
                result = ensure_members(self.workspace, self.project, people, actor_id=self.bot.id)
        except Exception as e:  # noqa: BLE001 - people are a bonus: the import goes on
            logger.exception("Plugin member creation failed", extra={"link": str(self.link.id)})
            self.warn(f"Could not add the people of {self.plugin.name} as members ({type(e).__name__}).")
            return
        if result.users_created:
            self.count("users_created", len(result.users_created))
        if result.workspace_members_added:
            self.count("workspace_members_added", len(result.workspace_members_added))
            self.warn(
                f"Added {len(result.workspace_members_added)} people from {self.plugin.name} to the workspace: "
                f"{_id_list(result.workspace_members_added)}."
            )
        if result.project_members_added:
            self.count("project_members_added", len(result.project_members_added))
            self.warn(
                f"Added {len(result.project_members_added)} people from {self.plugin.name} to this project: "
                f"{_id_list(result.project_members_added)}."
            )
        if result.workspace_members_added or result.project_members_added:
            # the caches of members and assignable people are stale now
            self._members = None
            self._assignable = None
        if result.left_out:
            self.warn(
                f"Not added as members (their Plane account or membership is deactivated): {_id_list(result.left_out)}."
            )

    # ------------------------------------------------------------------------------------------------------
    # Items
    # ------------------------------------------------------------------------------------------------------

    def process_item(self, item, importer):
        label = item.key or item.external_id
        for message in getattr(item, "warnings", None) or []:
            self.warn(str(message)[:500])
        if item.is_deleted:
            issue = self.mapped_issue(item.external_id)
            if issue is not None and self.archive_deleted and self.archive_issue(issue, item.url):
                self.counts["updated"] += 1
            else:
                self.counts["skipped"] += 1
            return
        if item.is_epic and self.epic_mode == EPIC_MODE_MODULE:
            self.upsert_module(item)
            self.counts["skipped"] += 1
            return

        content = item_hash(item)
        mapping = self.get_map(M.KIND_WORK_ITEM, item.external_id)
        map_fields = {
            "external_key": (item.key or "")[:255],
            "external_url": (item.url or "")[:1000],
            "external_updated_at": _as_datetime(item.updated_at),
            "content_hash": content,
        }
        if mapping is None:
            issue = self.create_issue(item, self.item_data(item))
            self.link_assets(self._unlinked_assets, issue_id=issue.id)
            self.set_map(M.KIND_WORK_ITEM, item.external_id, issue.id, **map_fields)
            self.counts["created"] += 1
            changed = True
        else:
            issue = Issue.objects.filter(pk=mapping.object_id, project=self.project).first()
            if issue is None:
                # deleted in Plane: not recreated
                self.counts["skipped"] += 1
                return
            changed = mapping.content_hash != content
            if changed:
                if self.update_issue(issue, self.item_data(item, issue), item.url):
                    self.counts["updated"] += 1
                else:
                    self.counts["skipped"] += 1
                self.set_map(M.KIND_WORK_ITEM, item.external_id, issue.id, mapping, **map_fields)
                issue.refresh_from_db()
            elif self.refresh_state_ids and self.refresh_state(issue, item):
                self.counts["updated"] += 1
            else:
                self.counts["skipped"] += 1
        if changed:
            self.set_cycle(issue, item.sprint)
            if self.epic_mode == EPIC_MODE_MODULE:
                self.set_epic_module(issue, item.epic_external_id)
        if changed:
            # parent: resolved after the page (it may come later); like other fields, only when the item changed
            parent = item.parent_external_id
            if not parent and self.epic_mode != EPIC_MODE_MODULE and item.epic_external_id:
                parent = item.epic_external_id
            self.parent_wanted[str(item.external_id)] = str(parent) if parent else None
        if self.import_comments and (changed or item.comments is not None):
            self.upsert_comments(issue, item, importer)
        if self.import_attachments and (changed or item.attachments is not None):
            self.upsert_attachments(issue, item, importer)
        # every item of a page changed in the source, maybe only its development links: read them for each one
        self.upsert_development(issue, item, importer)
        logger.debug("Imported %s", label)

    def resolve_parents(self):
        pending = dict(self.cursor.get(PENDING_PARENTS) or {})
        wanted = {**pending, **self.parent_wanted}
        still_pending = {}
        for child_id, parent_id in wanted.items():
            child = self.mapped_issue(child_id)
            if child is None:
                continue
            if parent_id is None:
                if (
                    child.parent_id
                    and M.objects.filter(
                        project=self.project, plugin_id=self.plugin.id, kind=M.KIND_WORK_ITEM, object_id=child.parent_id
                    ).exists()
                ):
                    try:
                        with transaction.atomic():
                            self.update_issue(child, {"parent_id": None})
                    except Exception as e:
                        self.error(child_id, f"Could not clear the parent: {e}")
                continue
            parent = self.mapped_issue(parent_id)
            if parent is None:
                still_pending[child_id] = parent_id
                continue
            if child.parent_id == parent.id or parent.id == child.id:
                continue
            try:
                with transaction.atomic():
                    self.update_issue(child, {"parent_id": str(parent.id)})
            except Exception as e:
                self.error(child_id, f"Could not set the parent: {e}")
        self.parent_wanted = {}
        if still_pending:
            self.cursor[PENDING_PARENTS] = still_pending
        else:
            self.cursor.pop(PENDING_PARENTS, None)

    def archive_missing(self, importer):
        if not self.archive_deleted:
            return
        existing = importer.list_external_ids()
        if existing is None:
            return
        existing = {str(i) for i in existing}
        mappings = M.objects.filter(project=self.project, plugin_id=self.plugin.id, kind=M.KIND_WORK_ITEM).exclude(
            external_id__in=existing
        )
        for mapping in mappings:
            issue = Issue.objects.filter(pk=mapping.object_id, project=self.project, archived_at__isnull=True).first()
            if issue is None:
                continue
            with transaction.atomic():
                if self.archive_issue(issue, mapping.external_url or None):
                    self.counts["updated"] += 1

    # ------------------------------------------------------------------------------------------------------
    # Failed items
    # ------------------------------------------------------------------------------------------------------

    def import_item(self, item, importer):
        """:meth:`process_item` in its own transaction. A failure is recorded (error + retry); True on success."""
        external_id = str(item.external_id)
        self.beat()
        try:
            with transaction.atomic():
                self.process_item(item, importer)
        except (PluginAuthError, SyncInterrupted):
            raise
        except Exception as e:
            logger.warning("Plugin import of %s failed: %s", external_id, e)
            self.error(external_id, _error_message(e))
            self.item_failed(external_id, item.key or external_id)
            return False
        finally:
            self._files = {}
            self._unlinked_assets = []
        self.retry.pop(external_id, None)
        return True

    def item_failed(self, external_id, label):
        """Count a failed attempt of ``external_id`` (once per run); the next run retries it, up to
        :data:`MAX_ITEM_ATTEMPTS` attempts."""
        if external_id in self._failed_now:
            return
        self._failed_now.add(external_id)
        if not self.can_fetch_items:
            self._not_retried.append(external_id)
            return
        attempts = self.retry.get(external_id, 0) + 1
        if attempts >= MAX_ITEM_ATTEMPTS:
            self.retry.pop(external_id, None)
            self.warn(
                f"Gave up on {label} after {MAX_ITEM_ATTEMPTS} attempts: it is imported again when it changes in "
                "the source."
            )
        elif external_id in self.retry or len(self.retry) < MAX_RETRY_IDS:
            self.retry[external_id] = attempts
        else:
            self._not_retried.append(external_id)

    def retry_failed(self, importer):
        """Import again the items that failed in earlier runs (``fetch_items``), before the new changes."""
        if not self.retry:
            return
        if not self.can_fetch_items:
            # e.g. the plugin dropped fetch_items: they wait for a change in the source like before
            self._not_retried.extend(self.retry)
            self.retry = {}
            return
        ids = list(self.retry)[:MAX_RETRIES_PER_RUN]
        for start in range(0, len(ids), RETRY_BATCH_SIZE):
            chunk = ids[start : start + RETRY_BATCH_SIZE]
            self.beat()
            try:
                items = list(importer.fetch_items(chunk) or [])
            except PluginAuthError:
                raise
            except NotImplementedError:
                self.can_fetch_items = False
                self._not_retried.extend(self.retry)
                self.retry = {}
                return
            except Exception as e:
                logger.warning("Plugin retry fetch failed: %s", e)
                self.warn(f"Could not fetch the work items to retry: {_error_message(e)}")
                for external_id in chunk:
                    self.item_failed(external_id, external_id)
                continue
            returned = set()
            self.ensure_people(items)
            for item in items:
                returned.add(str(item.external_id))
                self.import_item(item, importer)
            for external_id in chunk:
                if external_id not in returned:
                    # deleted in the source (or no longer visible / part of the link): nothing to retry
                    self.retry.pop(external_id, None)
            self.count("retried", len(chunk))
        self.resolve_parents()
        self.store_retry()
        ProjectPluginLink.objects.filter(pk=self.link.pk).update(cursor=self.cursor)

    def store_retry(self):
        if self.retry:
            self.cursor[RETRY] = dict(self.retry)
        else:
            self.cursor.pop(RETRY, None)

    def finish(self):
        """End of the run (also after a fatal error): the retry list into the cursor, and a warning for failed items
        the importer can't fetch again."""
        self.store_retry()
        if self._not_retried:
            ids = list(dict.fromkeys(self._not_retried))
            self.warn(
                f"{len(ids)} work item(s) that failed are only imported again when they change in the source: "
                f"{_id_list(ids)}."
            )

    # ------------------------------------------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------------------------------------------

    def execute(self, importer):
        has_more = False
        self.can_fetch_items = supports_fetch_items(importer)
        self.ensure_states(importer)
        self.retry_failed(importer)
        for _ in range(MAX_BATCHES_PER_RUN):
            cursor_in = {k: v for k, v in self.cursor.items() if not k.startswith("_")}
            self.beat()
            batch = importer.fetch_changes(cursor_in)
            if isinstance(batch, tuple):
                batch = ChangeBatch(
                    items=batch[0], cursor=batch[1], has_more=bool(batch[2]) if len(batch) > 2 else False
                )
            items = list(batch.items or [])
            self.ensure_people(items)
            for item in items:
                self.import_item(item, importer)
            self.resolve_parents()
            self.store_retry()
            reserved = {k: v for k, v in self.cursor.items() if k.startswith("_")}
            self.cursor = {**(batch.cursor or {}), **reserved}
            has_more = bool(batch.has_more)
            ProjectPluginLink.objects.filter(pk=self.link.pk).update(cursor=self.cursor)
            if not has_more:
                break
        if not has_more:
            self.archive_missing(importer)
            self.cursor[INITIAL_DONE] = True
            # the full pass of a state refresh reached the end
            self.cursor.pop(REFRESH_STATES, None)
        return has_more


def _retry_entries(value):
    entries = {}
    for external_id, attempts in (value or {}).items() if isinstance(value, dict) else ():
        try:
            entries[str(external_id)] = max(int(attempts), 0)
        except (TypeError, ValueError):
            entries[str(external_id)] = 0
    return entries


def _refresh_ids(value):
    """The state ids of a ``_refresh_states`` cursor entry."""
    return [str(i) for i in value] if isinstance(value, list) else []


def _is_triage(state):
    return bool(state.is_triage) or state.group == StateGroup.TRIAGE.value


def supports_fetch_items(importer):
    """Whether ``importer`` implements :meth:`Importer.fetch_items`."""
    method = getattr(type(importer), "fetch_items", None)
    return callable(method) and method is not Importer.fetch_items


def supports_list_statuses(importer):
    """Whether ``importer`` implements :meth:`Importer.list_statuses`."""
    method = getattr(type(importer), "list_statuses", None)
    return callable(method) and method is not Importer.list_statuses


def _id_list(ids):
    ids = list(ids)
    listed = ", ".join(ids[:MAX_LISTED_IDS])
    return f"{listed} and {len(ids) - MAX_LISTED_IDS} more" if len(ids) > MAX_LISTED_IDS else listed


def _error_message(error):
    detail = getattr(error, "detail", None)
    if detail is not None:
        return json.dumps(detail, cls=DjangoJSONEncoder)[:500]
    return getattr(error, "message", None) or str(error) or type(error).__name__


def _mime(value):
    mime = str(value or "").split(";")[0].strip().lower()
    return "image/jpeg" if mime in ("image/jpg", "image/pjpeg") else mime


def attachment_type(mime_type, filename):
    """The type to store an attachment with: its own when Plane accepts it (``ATTACHMENT_MIME_TYPES``), else the type
    guessed from the file name, else ``application/octet-stream`` when accepted; None when nothing fits."""
    allowed = set(getattr(settings, "ATTACHMENT_MIME_TYPES", []) or [])
    mime = _mime(mime_type) or "application/octet-stream"
    if not allowed or mime in allowed:
        return mime
    guessed = _mime(mimetypes.guess_type(str(filename or ""))[0])
    if guessed and guessed in allowed:
        return guessed
    if "application/octet-stream" in allowed:
        return "application/octet-stream"
    return None


def image_type(mime_type, filename):
    """The type of an image the editor shows inline (:data:`INLINE_IMAGE_TYPES`), from the type or the file name."""
    for candidate in (_mime(mime_type), _mime(mimetypes.guess_type(str(filename or ""))[0])):
        if candidate in INLINE_IMAGE_TYPES:
            return candidate
    return None


def _image_component(asset_id, width=None, height=None):
    """The editor's image node for an uploaded description / comment image."""
    attrs = [f'src="{asset_id}"']
    try:
        width = int(width) if width else None
        height = int(height) if height else None
    except (TypeError, ValueError):
        width = height = None
    if width:
        if width > MAX_INLINE_IMAGE_WIDTH:
            height = round(height * MAX_INLINE_IMAGE_WIDTH / width) if height else None
            width = MAX_INLINE_IMAGE_WIDTH
        attrs.append(f'width="{width}px"')
        if height:
            attrs += [f'height="{height}px"', f'aspectratio="{width / height:.4f}"']
        else:
            attrs.append('height="auto"')
    attrs += ['alignment="left"', 'status="uploaded"']
    return f"<image-component {' '.join(attrs)}></image-component>"


def _http_url(value, max_length=2000):
    url = str(value or "").strip()
    if len(url) > max_length or any(ord(c) < 32 for c in url):
        return ""
    return url if url.lower().startswith(("https://", "http://")) else ""


def _development_values(link):
    """The ``IssueDevelopmentLink`` fields of an :class:`ExternalDevelopmentLink` (None when it is not usable)."""
    kind = str(getattr(link, "kind", "") or "")
    repository = str(getattr(link, "repository", "") or "").strip().strip("/")[:255]
    external_id = str(getattr(link, "external_id", "") or "").strip()[:255]
    if kind not in DEV_KINDS or not repository or not external_id:
        return None
    state = str(link.state or "").lower()
    if kind == DEV_COMMIT or state not in DEV_STATES:
        state = ""
    return {
        "kind": kind,
        "repository_full_name": repository,
        "external_id": external_id,
        "url": _http_url(link.url),
        "title": str(link.title or "").strip()[:512],
        "state": state,
        "author_login": str(link.author_login or "").strip()[:255],
        "author_avatar_url": _http_url(link.author_avatar_url),
        "occurred_at": _as_datetime(link.occurred_at),
    }


def plugin_context(plugin, link):
    """The :class:`PluginContext` of a project link (decrypted workspace and instance settings)."""
    from plane.db.models import WorkspacePlugin
    from plane.plugins.config import decrypt_settings
    from plane.plugins.registry import get_instance_settings

    workspace_plugin = WorkspacePlugin.objects.filter(workspace_id=link.workspace_id, plugin_id=plugin.id).first()
    return PluginContext(
        plugin=plugin,
        workspace=link.project.workspace,
        workspace_settings=decrypt_settings(
            plugin.get_workspace_settings_schema(), workspace_plugin.settings if workspace_plugin else {}
        ),
        project=link.project,
        project_settings=dict(link.settings or {}),
        instance_settings=get_instance_settings(plugin),
    )


def sync_link(link, trigger=PluginSyncRun.TRIGGER_SCHEDULED, heartbeat=None):
    """Run one sync of ``link`` (the caller holds the link's lock; ``heartbeat`` is called while the run makes
    progress, see :class:`SyncInterrupted`). Returns the :class:`PluginSyncRun`."""
    from plane.plugins.registry import get_plugin, is_enabled_for_workspace

    plugin = get_plugin(link.plugin_id)
    now = timezone.now()
    if plugin is None or not plugin.is_importer or not is_enabled_for_workspace(link.plugin_id, link.workspace_id):
        run = PluginSyncRun.objects.create(
            link=link,
            workspace_id=link.workspace_id,
            project_id=link.project_id,
            plugin_id=link.plugin_id,
            trigger=trigger,
            status=PluginSyncRun.STATUS_SKIPPED,
            started_at=now,
            finished_at=now,
            warnings=["The plugin is not enabled for this workspace."],
        )
        return run

    state = _Run(link, plugin, trigger, heartbeat=heartbeat)
    ProjectPluginLink.objects.filter(pk=link.pk).update(status=ProjectPluginLink.STATUS_SYNCING)
    fatal = None
    interrupted = False
    has_more = False
    context = None
    try:
        context = plugin_context(plugin, link)
        state.configure(context)
        importer = plugin.get_importer(context)
        has_more = state.execute(importer)
    except SyncInterrupted as e:
        fatal = e.message
        interrupted = True
    except PluginAuthError as e:
        fatal = f"{e.message} Check the credentials in the workspace integration settings."
    except PluginError as e:
        fatal = e.message
    except Exception as e:  # noqa: BLE001 - a broken plugin must not break the worker
        logger.exception("Plugin sync failed", extra={"plugin": link.plugin_id, "link": str(link.id)})
        fatal = f"Unexpected error ({type(e).__name__})."
    state.finish()

    finished = timezone.now()
    run = state.run
    if fatal:
        status = PluginSyncRun.STATUS_ERROR
        if len(state.errors) < MAX_ERRORS:
            state.errors.append({"external_id": None, "message": fatal})
    elif state.counts["failed"]:
        status = PluginSyncRun.STATUS_PARTIAL
    else:
        status = PluginSyncRun.STATUS_SUCCESS
    run.status = status
    run.finished_at = finished
    run.created_count = state.counts["created"]
    run.updated_count = state.counts["updated"]
    run.skipped_count = state.counts["skipped"]
    run.failed_count = state.counts["failed"]
    run.errors = state.errors
    run.warnings = state.warnings
    run.details = state.details
    run.has_more = has_more
    run.save(disable_auto_set_user=True)
    if interrupted:
        # the link (status, cursor, next sync) belongs to the run that took over
        return run

    # the link's own interval, else the instance default (it may have changed since the link was saved)
    if context is not None:
        interval = sync_interval_minutes(context)
    else:
        interval = max(int(link.sync_interval_minutes or 0), MIN_SYNC_INTERVAL_MINUTES)
    link_status = {
        PluginSyncRun.STATUS_ERROR: ProjectPluginLink.STATUS_ERROR,
        PluginSyncRun.STATUS_PARTIAL: ProjectPluginLink.STATUS_PARTIAL,
    }.get(status, ProjectPluginLink.STATUS_SUCCESS)
    last_error = fatal or (state.errors[0]["message"] if state.errors else None)
    ProjectPluginLink.objects.filter(pk=link.pk).update(
        status=link_status,
        last_sync_at=finished,
        last_error=last_error,
        cursor=state.cursor,
        sync_interval_minutes=interval,
        # more pages waiting: continue on the next scheduler tick
        next_sync_at=finished if has_more else finished + timedelta(minutes=interval),
    )
    return run
