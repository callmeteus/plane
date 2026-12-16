# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The Jira importer: the issues of one Jira board (plus an optional JQL) into a Plane project.

APIs (Jira Cloud): the board's issues are listed with the Jira Software "Get issues for board (enhanced)"
(``GET /rest/software/1.0/board/{id}/issue``, token pagination; it replaces ``/rest/agile/1.0/board/{id}/issue``,
removed on 30 January 2027), which returns fields in the old (wiki text) format, so only ``id`` and ``updated``
are listed and the issues are then read with ``POST /rest/api/3/issue/bulkfetch`` (Atlassian Document Format).

Incremental sync (the cursor):

- ``since``: ``updated`` of the newest issue imported; the next query is
  ``updated >= <since, to the minute, minus 1 minute> ORDER BY updated ASC`` (JQL dates are in the account's time
  zone, from ``/myself``). ``seen`` (issue id → ``updated``) holds the issues of that overlap window, so they are
  not read again. Up to 100 new issues per page; the cursor moves after each page, so an interrupted import resumes.
  ``token``: when more than a page of issues share the overlap window, the next page token of that window.
- ``epics``: epics imported because an issue belongs to them (scrum boards don't list epics): id → [key, updated].
  They are re-read when the board has no more changes, and count as existing for the deletion check.
- ``fields``: the custom field ids found by name/schema (Sprint, Epic Link, story points, Start date).
- ``ids_checked_at``: the last deletion check (``archive_deleted``), at most every
  :data:`DELETION_CHECK_MINUTES`.

Images pasted in descriptions and comments become inline images (matched to the issue's attachments through
``renderedFields``, see :mod:`plane.plugins.jira.media`); they are imported as attachments too, like Jira lists them.
Pull requests, branches and commits come from the dev-status API (:mod:`plane.plugins.jira.development`). The
assignee, the reporter and the comment authors are listed as ``people`` (link option ``create_members``).
"""

# Python imports
import logging
import re
from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone
from html import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Django imports
from django.utils import timezone

# Module imports
from plane.plugins.base import PluginAuthError, PluginError, PluginValidationError
from plane.plugins.importer import (
    ChangeBatch,
    ExternalAttachment,
    ExternalComment,
    ExternalItem,
    ExternalSprint,
    ExternalStatus,
    ExternalUser,
    Importer,
    inline_image_html,
)

from .adf import adf_to_html, media_nodes
from .client import jira_client
from .media import map_media, rendered_attachment_ids

logger = logging.getLogger("plane.worker")

PAGE_SIZE = 100
BULK_SIZE = 100
MAX_COMMENT_PAGES = 50
MAX_ID_PAGES = 300
DELETION_CHECK_MINUTES = 60
WINDOW_OVERLAP = timedelta(minutes=1)

BASE_FIELDS = (
    "summary",
    "description",
    "status",
    "priority",
    "assignee",
    "reporter",
    "labels",
    "parent",
    "issuetype",
    "created",
    "updated",
    "duedate",
    "attachment",
    "comment",
)

SPRINT_SCHEMA = "com.pyxis.greenhopper.jira:gh-sprint"
EPIC_LINK_SCHEMA = "com.pyxis.greenhopper.jira:gh-epic-link"
STORY_POINTS_SCHEMA = "com.pyxis.greenhopper.jira:jsw-story-points"
STORY_POINTS_NAMES = ("story points", "story point estimate")
TIME_ESTIMATE_FIELDS = ("timeoriginalestimate", "aggregatetimeoriginalestimate", "timeestimate")

PRIORITY_MAP = {
    "highest": "urgent",
    "blocker": "urgent",
    "high": "high",
    "critical": "high",
    "medium": "medium",
    "major": "medium",
    "low": "low",
    "lowest": "low",
    "minor": "low",
    "trivial": "low",
}
CANCELLED_RE = re.compile(r"cancel|won'?t (do|fix)|rejected|declined|abandoned|duplicate|invalid", re.IGNORECASE)
ORDER_BY_RE = re.compile(r"\border\s+by\b.*$", re.IGNORECASE | re.DOTALL)
LEGACY_SPRINT_RE = re.compile(r"(\w+)=(.*?)(?=,\w+=|\]$)")


# --------------------------------------------------------------------------------------------------------------
# Mapping helpers
# --------------------------------------------------------------------------------------------------------------


def parse_datetime(value):
    """An aware UTC datetime from Jira's ``2026-01-01T10:00:00.000+0000`` (None when missing or invalid)."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace("Z", "+00:00")
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed.astimezone(dt_timezone.utc)


def parse_date(value):
    if not value or not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _iso(value):
    return value.isoformat() if value else None


def map_priority(priority):
    name = str((priority or {}).get("name") or "").strip().lower() if isinstance(priority, dict) else ""
    return PRIORITY_MAP.get(name, "none")


def map_status_category(status):
    """The Plane state group of a Jira status (``statusCategory.key``: new / indeterminate / done)."""
    if not isinstance(status, dict):
        return ""
    name = str(status.get("name") or "")
    key = str((status.get("statusCategory") or {}).get("key") or "").lower()
    if key == "new":
        return "backlog" if "backlog" in name.lower() else "unstarted"
    if key in ("indeterminate", "in-flight"):
        return "started"
    if key == "done":
        return "cancelled" if CANCELLED_RE.search(name) else "completed"
    return ""


def is_epic_type(issuetype):
    if not isinstance(issuetype, dict):
        return False
    level = issuetype.get("hierarchyLevel")
    if level is not None:
        try:
            return int(level) == 1
        except (TypeError, ValueError):
            pass
    return str(issuetype.get("name") or "").strip().lower() == "epic"


def is_subtask_type(issuetype):
    if not isinstance(issuetype, dict):
        return False
    if issuetype.get("subtask"):
        return True
    try:
        return int(issuetype.get("hierarchyLevel")) == -1
    except (TypeError, ValueError):
        return False


def _legacy_sprint(text):
    """``com.atlassian.greenhopper.service.sprint.Sprint@1[id=1,state=ACTIVE,name=S 1,...]`` (old API format)."""
    if not isinstance(text, str) or "[" not in text:
        return None
    body = text[text.index("[") + 1 :]
    values = {k: v for k, v in LEGACY_SPRINT_RE.findall(body)}
    if not values.get("id"):
        return None
    return {
        "id": values.get("id"),
        "name": values.get("name"),
        "state": values.get("state"),
        "boardId": values.get("rapidViewId"),
        "startDate": None if values.get("startDate") in (None, "<null>") else values.get("startDate"),
        "endDate": None if values.get("endDate") in (None, "<null>") else values.get("endDate"),
        "completeDate": None if values.get("completeDate") in (None, "<null>") else values.get("completeDate"),
    }


def pick_sprint(value, board_id=None):
    """The sprint an issue is in: its open sprint (active before future), else its latest closed sprint; sprints of
    ``board_id`` first."""
    raw = value if isinstance(value, list) else [value] if value else []
    sprints = []
    for entry in raw:
        sprint = entry if isinstance(entry, dict) else _legacy_sprint(entry)
        if sprint and sprint.get("id") is not None:
            sprints.append(sprint)
    if not sprints:
        return None
    board = str(board_id) if board_id is not None else None

    def other_board(s):
        return board is not None and s.get("boardId") is not None and str(s.get("boardId")) != board

    def state(s):
        return str(s.get("state") or "").lower()

    open_sprints = [s for s in sprints if state(s) in ("active", "future")]
    if open_sprints:
        chosen = sorted(open_sprints, key=lambda s: (state(s) != "active", other_board(s)))[0]
    else:

        def newest(s):
            moment = parse_datetime(s.get("completeDate")) or parse_datetime(s.get("endDate"))
            return moment.timestamp() if moment else 0

        chosen = sorted(sprints, key=lambda s: (other_board(s), -newest(s), -_int(s.get("id"))))[0]
    return ExternalSprint(
        external_id=str(chosen["id"]),
        name=str(chosen.get("name") or f"Sprint {chosen['id']}"),
        start_date=parse_datetime(chosen.get("startDate")),
        end_date=parse_datetime(chosen.get("endDate")),
        state=state(chosen),
    )


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _user(value):
    """(email, display name) of a Jira user (the email may be hidden by the user's privacy settings)."""
    if not isinstance(value, dict):
        return "", ""
    return str(value.get("emailAddress") or "").strip(), str(value.get("displayName") or "").strip()


def person(value):
    """The :class:`ExternalUser` of a Jira user, or None. Apps (``accountType`` "app") and Service Management
    customers ("customer") are bots for the importer: only Atlassian accounts ("atlassian") become members."""
    if not isinstance(value, dict) or not (value.get("accountId") or value.get("emailAddress")):
        return None
    email, name = _user(value)
    account_type = str(value.get("accountType") or "atlassian").lower()
    avatars = value.get("avatarUrls") if isinstance(value.get("avatarUrls"), dict) else {}
    return ExternalUser(
        external_id=str(value.get("accountId") or email),
        email=email,
        name=name,
        avatar_url=str(avatars.get("48x48") or ""),
        is_bot=account_type != "atlassian",
        is_active=value.get("active") is not False,
    )


IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".tif", ".tiff", ".heic")


def is_image(attachment):
    return str(attachment.mime_type or "").lower().startswith("image/") or str(
        attachment.filename or ""
    ).lower().endswith(IMAGE_EXTENSIONS)


def discover_fields(rows, estimation_field=None):
    """The custom field ids the importer reads, from ``GET /rest/api/3/field`` (by schema, else by name)."""
    found = {"sprint": None, "epic_link": None, "story_points": [], "start_date": None}
    by_name = {}
    for row in rows or []:
        if not isinstance(row, dict) or not row.get("id"):
            continue
        field_id = str(row["id"])
        name = str(row.get("name") or "").strip().lower()
        schema = row.get("schema") or {}
        custom = schema.get("custom") or ""
        by_name.setdefault(name, row)
        if custom == SPRINT_SCHEMA and not found["sprint"]:
            found["sprint"] = field_id
        elif custom == EPIC_LINK_SCHEMA and not found["epic_link"]:
            found["epic_link"] = field_id
        elif custom == STORY_POINTS_SCHEMA or (name in STORY_POINTS_NAMES and schema.get("type") == "number"):
            if field_id not in found["story_points"]:
                found["story_points"].append(field_id)
        elif name == "start date" and schema.get("type") == "date" and not found["start_date"]:
            found["start_date"] = field_id
    if not found["sprint"] and by_name.get("sprint"):
        found["sprint"] = str(by_name["sprint"]["id"])
    if not found["epic_link"] and by_name.get("epic link"):
        found["epic_link"] = str(by_name["epic link"]["id"])
    if estimation_field and estimation_field not in TIME_ESTIMATE_FIELDS:
        found["story_points"] = [estimation_field] + [f for f in found["story_points"] if f != estimation_field]
    return found


def clean_jql(jql):
    """The user's extra JQL without an ``ORDER BY`` (the importer orders by ``updated``)."""
    return ORDER_BY_RE.sub("", str(jql or "")).strip()


# --------------------------------------------------------------------------------------------------------------
# Importer
# --------------------------------------------------------------------------------------------------------------


class JiraImporter(Importer):
    def __init__(self, context):
        super().__init__(context)
        self.client = jira_client(self.workspace_settings)
        self.site = self.client.base_url
        self.board_id = str(self.project_settings.get("board_id") or "").strip() or None
        self.jql_filter = clean_jql(self.project_settings.get("jql_filter"))
        self._config = None
        self._fields = None
        self._tz = None
        self._epics = None
        self._ids_due = False

    # -- API helpers ---------------------------------------------------------------------------------------------

    def _require_board(self):
        if not self.board_id or not self.board_id.isdigit():
            raise PluginValidationError("Pick a Jira board.", field="board_id")
        return self.board_id

    def board_config(self):
        if self._config is None:
            self._config = self.client.get_json(f"/rest/agile/1.0/board/{self._require_board()}/configuration")
        return self._config

    def _estimation_field(self):
        try:
            estimation = self.board_config().get("estimation") or {}
        except PluginAuthError:
            raise
        except PluginError:
            return None
        if estimation.get("type") != "field":
            return None
        return (estimation.get("field") or {}).get("fieldId")

    def _load_fields(self, cursor):
        if self._fields is not None:
            return self._fields
        try:
            rows = self.client.get_json("/rest/api/3/field")
            self._fields = discover_fields(rows, self._estimation_field())
        except PluginAuthError:
            raise
        except PluginError:
            cached = cursor.get("fields")
            if not isinstance(cached, dict):
                raise
            self._fields = cached
        return self._fields

    def _load_tz(self):
        if self._tz is None:
            me = self.client.get_json("/rest/api/3/myself")
            try:
                self._tz = ZoneInfo(str((me or {}).get("timeZone") or "UTC"))
            except (ZoneInfoNotFoundError, ValueError):
                self._tz = ZoneInfo("UTC")
        return self._tz

    def _field_list(self):
        fields = list(BASE_FIELDS)
        custom = self._fields or {}
        for key in ("sprint", "epic_link", "start_date"):
            if custom.get(key):
                fields.append(custom[key])
        fields += [f for f in custom.get("story_points") or [] if f not in fields]
        return fields

    def bulk_fetch(self, ids_or_keys, fields=None):
        """The issues (v3, ADF), in chunks of :data:`BULK_SIZE`; missing / forbidden ones are left out. A full read
        (no ``fields``) also asks for ``renderedFields``: the HTML of the description and comments says which
        attachment each image shows (see :mod:`plane.plugins.jira.media`)."""
        issues = []
        wanted = [str(i) for i in ids_or_keys if i]
        for start in range(0, len(wanted), BULK_SIZE):
            chunk = wanted[start : start + BULK_SIZE]
            body = {"issueIdsOrKeys": chunk, "fields": fields or self._field_list(), "fieldsByKeys": False}
            if not fields:
                body["expand"] = ["renderedFields"]
            data = self.client.post_json("/rest/api/3/issue/bulkfetch", body)
            issues += [i for i in (data or {}).get("issues") or [] if isinstance(i, dict) and i.get("id")]
        return issues

    def list_board_issues(self, jql, token=None, fields="updated"):
        params = {"jql": jql, "fields": fields, "maxResults": PAGE_SIZE}
        if token:
            params["nextPageToken"] = token
        return self.client.get_json(f"/rest/software/1.0/board/{self._require_board()}/issue", params=params)

    # -- incremental fetch ---------------------------------------------------------------------------------------

    @staticmethod
    def window_start(since):
        return since.replace(second=0, microsecond=0) - WINDOW_OVERLAP

    def build_jql(self, window=None):
        parts = []
        if self.jql_filter:
            parts.append(f"({self.jql_filter})")
        if window is not None:
            local = window.astimezone(self._load_tz()).strftime("%Y-%m-%d %H:%M")
            parts.append(f'updated >= "{local}"')
        return f"{' AND '.join(parts)} ORDER BY updated ASC, key ASC".strip()

    def fetch_changes(self, cursor):
        self._require_board()
        cursor = dict(cursor or {})
        self._load_fields(cursor)
        stored = {str(k): v for k, v in (cursor.get("epics") or {}).items() if isinstance(v, list)}
        # epics fetched earlier in this run (fetch_items) are newer than the stored ones
        self._epics = {**stored, **(self._epics or {})}
        since = parse_datetime(cursor.get("since"))
        seen = {str(k): v for k, v in (cursor.get("seen") or {}).items()}
        window = self.window_start(since) if since else None
        window_key = _iso(window) or ""
        token = cursor.get("token") if cursor.get("token_window") == window_key else None
        jql = self.build_jql(window)
        try:
            page = self.list_board_issues(jql, token)
        except PluginAuthError:
            raise
        except PluginError as e:
            if not token or e.code != "http_400":
                raise
            # an expired page token: start the window again
            token = None
            page = self.list_board_issues(jql)

        listing = []
        for issue in (page or {}).get("issues") or []:
            updated = parse_datetime(((issue or {}).get("fields") or {}).get("updated"))
            if issue.get("id") and updated:
                listing.append((str(issue["id"]), _iso(updated)))
        next_token = None if (page or {}).get("isLast") else (page or {}).get("nextPageToken") or None
        fresh = [(issue_id, updated) for issue_id, updated in listing if seen.get(issue_id) != updated]
        take = fresh[:BULK_SIZE]

        items = self.items_for([issue_id for issue_id, _ in take], seen) if take else []

        new_since = since
        for issue_id, updated in take:
            seen[issue_id] = updated
            moment = parse_datetime(updated)
            if new_since is None or moment > new_since:
                new_since = moment
        new_window = self.window_start(new_since) if new_since else None
        if new_window is not None:
            seen = {k: v for k, v in seen.items() if (parse_datetime(v) or new_window) >= new_window}

        if take:
            has_more = len(fresh) > len(take) or next_token is not None
            # same window: read the same page again (its imported issues are skipped); new window: start over
            token = token if _iso(new_window) == window_key else None
        else:
            has_more = next_token is not None
            token = next_token

        out = {"since": _iso(new_since), "seen": seen, "fields": self._fields}
        if token:
            out.update(token=token, token_window=_iso(new_window) or "")
        if not has_more:
            items += self.refresh_epics()
            checked = parse_datetime(cursor.get("ids_checked_at"))
            if self.project_settings.get("archive_deleted") and (
                checked is None or timezone.now() - checked >= timedelta(minutes=DELETION_CHECK_MINUTES)
            ):
                self._ids_due = True
                out["ids_checked_at"] = _iso(timezone.now())
            elif cursor.get("ids_checked_at"):
                out["ids_checked_at"] = cursor["ids_checked_at"]
        elif cursor.get("ids_checked_at"):
            out["ids_checked_at"] = cursor["ids_checked_at"]
        out["epics"] = self._epics
        return ChangeBatch(items=items, cursor=out, has_more=has_more)

    def items_for(self, issue_ids, seen=None):
        """Items for ``issue_ids``, plus the epics they belong to that were never imported."""
        raws = self.bulk_fetch(issue_ids)
        order = {issue_id: index for index, issue_id in enumerate(issue_ids)}
        raws.sort(key=lambda r: order.get(str(r["id"]), len(order)))
        known_ids = {str(r["id"]) for r in raws} | set(self._epics) | set(seen or {})
        keys = {str(r.get("key")): str(r["id"]) for r in raws if r.get("key")}
        keys.update({v[0]: k for k, v in self._epics.items() if v and v[0]})

        wanted_epics = set()
        for raw in raws:
            epic_id, epic_key = self._epic_reference(raw)
            if epic_id and epic_id not in known_ids:
                wanted_epics.add(epic_id)
            elif epic_key and epic_key not in keys:
                wanted_epics.add(epic_key)
        epic_raws = self.bulk_fetch(sorted(wanted_epics)) if wanted_epics else []
        for raw in epic_raws:
            if raw.get("key"):
                keys[str(raw["key"])] = str(raw["id"])
            updated = _iso(parse_datetime((raw.get("fields") or {}).get("updated")))
            self._epics[str(raw["id"])] = [str(raw.get("key") or ""), updated]
        return [self.to_item(raw, keys, force_epic=True) for raw in epic_raws] + [
            self.to_item(raw, keys) for raw in raws
        ]

    def fetch_items(self, external_ids):
        """The items to retry (bulkfetch, up to 100 ids per call), plus the epics they belong to that were never
        imported. Issues that no longer exist or can't be seen are left out."""
        self._load_fields({})
        if self._epics is None:
            self._epics = {}
        ids = [str(i) for i in external_ids if i]
        items = []
        for start in range(0, len(ids), BULK_SIZE):
            items += self.items_for(ids[start : start + BULK_SIZE])
        return items

    def refresh_epics(self):
        """The epics imported by reference that changed since (they are not listed by scrum boards)."""
        if not self._epics:
            return []
        current = self.bulk_fetch(list(self._epics), fields=["updated"])
        existing = {str(r["id"]): _iso(parse_datetime((r.get("fields") or {}).get("updated"))) for r in current}
        changed = [k for k, v in existing.items() if self._epics.get(k, [None, None])[1] != v]
        # epics deleted (or no longer visible) are forgotten; the deletion check then archives them
        self._epics = {k: [v[0], existing[k]] for k, v in self._epics.items() if k in existing}
        if not changed:
            return []
        raws = self.bulk_fetch(changed)
        keys = {v[0]: k for k, v in self._epics.items() if v and v[0]}
        return [self.to_item(raw, keys, force_epic=True) for raw in raws]

    # -- mapping -------------------------------------------------------------------------------------------------

    def _epic_reference(self, raw):
        """(epic id, epic key) of an issue: its parent when that is an epic, else the legacy Epic Link (a key)."""
        fields = raw.get("fields") or {}
        issuetype = fields.get("issuetype") or {}
        parent = fields.get("parent")
        if isinstance(parent, dict) and parent.get("id"):
            parent_type = (parent.get("fields") or {}).get("issuetype") or {}
            if not is_subtask_type(issuetype) and not is_epic_type(issuetype) and is_epic_type(parent_type):
                return str(parent["id"]), None
            return None, None
        epic_link = (self._fields or {}).get("epic_link")
        value = fields.get(epic_link) if epic_link else None
        if isinstance(value, dict):
            value = value.get("key")
        if isinstance(value, str) and value.strip() and not is_epic_type(issuetype):
            return None, value.strip()
        return None, None

    def to_item(self, raw, keys=None, force_epic=False):
        fields = raw.get("fields") or {}
        issue_id = str(raw["id"])
        key = str(raw.get("key") or "")
        issuetype = fields.get("issuetype") or {}
        custom = self._fields or {}
        warnings = []

        parent_id = epic_id = None
        parent = fields.get("parent")
        epic_ref, epic_key = self._epic_reference(raw)
        if epic_ref:
            epic_id = epic_ref
        elif isinstance(parent, dict) and parent.get("id"):
            parent_id = str(parent["id"])
        elif epic_key:
            epic_id = (keys or {}).get(epic_key)

        people = [p for p in (person(fields.get("assignee")), person(fields.get("reporter"))) if p is not None]
        files = self._files(fields.get("attachment"))
        rendered = raw.get("renderedFields") if isinstance(raw.get("renderedFields"), dict) else {}
        description, inline_images = self.rich_text(fields.get("description"), rendered.get("description"), files)
        rendered_comments = {
            str(c.get("id")): c.get("body")
            for c in (rendered.get("comment") or {}).get("comments") or []
            if isinstance(c, dict) and c.get("id")
        }

        assignee_emails = []
        assignee = fields.get("assignee")
        if isinstance(assignee, dict):
            email, name = _user(assignee)
            if email:
                assignee_emails.append(email)
            else:
                warnings.append(
                    f"{key or issue_id}: the email of the assignee {name or 'in Jira'} is hidden by their Atlassian "
                    "privacy settings, so the work item was left unassigned."
                )
        reporter_email, reporter_name = _user(fields.get("reporter"))

        status = fields.get("status") or {}
        estimate = None
        for field_id in custom.get("story_points") or []:
            estimate = _number(fields.get(field_id))
            if estimate is not None:
                break

        return ExternalItem(
            external_id=issue_id,
            key=key,
            url=f"{self.site}/browse/{key}" if key else "",
            title=str(fields.get("summary") or key or issue_id),
            description_html=description,
            inline_images=inline_images,
            status_id=str(status.get("id") or ""),
            status_name=str(status.get("name") or ""),
            status_category=map_status_category(status),
            priority=map_priority(fields.get("priority")),
            assignee_emails=assignee_emails,
            reporter_email=reporter_email,
            reporter_name=reporter_name,
            labels=[str(label) for label in fields.get("labels") or [] if label],
            parent_external_id=parent_id,
            epic_external_id=epic_id,
            is_epic=force_epic or is_epic_type(issuetype),
            sprint=pick_sprint(fields.get(custom["sprint"]), self.board_id) if custom.get("sprint") else None,
            created_at=parse_datetime(fields.get("created")),
            updated_at=parse_datetime(fields.get("updated")),
            start_date=parse_date(fields.get(custom["start_date"])) if custom.get("start_date") else None,
            due_date=parse_date(fields.get("duedate")),
            estimate=estimate,
            comments=self._comments(issue_id, fields["comment"], files, rendered_comments, people)
            if "comment" in fields
            else None,
            attachments=list(files.values()) if "attachment" in fields else None,
            warnings=warnings,
            people=people,
        )

    # -- rich text and images ------------------------------------------------------------------------------------

    def _files(self, value):
        """``{attachment id: ExternalAttachment}`` of the issue's ``attachment`` field."""
        files = {}
        for raw in value or []:
            if isinstance(raw, dict) and raw.get("id"):
                attachment = self.attachment(raw)
                files[attachment.external_id] = attachment
        return files

    def rich_text(self, document, rendered_html, files):
        """``(html, inline images)`` of an ADF description / comment: images that are attachments of the issue become
        inline image placeholders (the framework uploads them), other files their name (see
        :mod:`plane.plugins.jira.media` for how a media node is matched to an attachment)."""
        nodes = media_nodes(document) if isinstance(document, dict) and files else []
        if not nodes:
            return adf_to_html(document), []
        mapping = map_media(nodes, rendered_attachment_ids(rendered_html), {k: f.filename for k, f in files.items()})
        inline = {}

        def media(node):
            attachment = files.get(mapping.get(id(node)))
            if attachment is None:
                return None
            if not is_image(attachment):
                return f"<p><em>[{escape(f'Attachment: {attachment.filename}')}]</em></p>"
            inline[attachment.external_id] = attachment
            attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
            return inline_image_html(attachment.external_id, attrs.get("width"), attrs.get("height"))

        html = adf_to_html(document, media)
        return html, list(inline.values())

    # -- comments ------------------------------------------------------------------------------------------------

    def _comment(self, raw, files=None, rendered_html=None, people=None):
        email, name = _user(raw.get("author"))
        author = person(raw.get("author"))
        if author is not None and people is not None:
            people.append(author)
        if rendered_html is None:
            rendered_html = raw.get("renderedBody")
        body, inline_images = self.rich_text(raw.get("body"), rendered_html, files or {})
        return ExternalComment(
            external_id=str(raw["id"]),
            body_html=body or "<p></p>",
            author_email=email,
            author_name=name,
            created_at=parse_datetime(raw.get("created")),
            updated_at=parse_datetime(raw.get("updated")),
            inline_images=inline_images,
        )

    def _comments(self, issue_id, value, files=None, rendered=None, people=None):
        value = value or {}
        rows = [c for c in value.get("comments") or [] if isinstance(c, dict) and c.get("id")]
        total = _int(value.get("total"))
        if total > len(rows):
            return self.fetch_comment_rows(issue_id, files, people)
        return [self._comment(c, files, (rendered or {}).get(str(c["id"])), people) for c in rows]

    def fetch_comment_rows(self, issue_id, files=None, people=None):
        comments = []
        start = 0
        for _ in range(MAX_COMMENT_PAGES):
            page = self.client.get_json(
                f"/rest/api/3/issue/{issue_id}/comment",
                params={"startAt": start, "maxResults": PAGE_SIZE, "orderBy": "created", "expand": "renderedBody"},
            )
            rows = [c for c in (page or {}).get("comments") or [] if isinstance(c, dict) and c.get("id")]
            comments += [self._comment(c, files, None, people) for c in rows]
            start += len(rows)
            if not rows or start >= _int((page or {}).get("total")):
                break
        return comments

    def fetch_comments(self, item):
        files = {str(a.external_id): a for a in item.attachments or []}
        return self.fetch_comment_rows(item.external_id, files)

    # -- development ---------------------------------------------------------------------------------------------

    def fetch_development(self, item):
        """Pull requests, branches and commits of the issue (Jira's dev-status API, see
        :mod:`plane.plugins.jira.development`)."""
        from .development import fetch_development

        return fetch_development(self.client, item.external_id, parse_datetime)

    def attachment(self, raw):
        attachment_id = str(raw.get("id") or "")
        url = f"{self.site}/rest/api/3/attachment/content/{attachment_id}?redirect=false"
        limit = self.attachment_max_bytes
        return ExternalAttachment(
            external_id=attachment_id,
            filename=str(raw.get("filename") or attachment_id),
            size=_int(raw.get("size")),
            mime_type=str(raw.get("mimeType") or "application/octet-stream"),
            download=lambda: self.client.download(url, limit, headers={"Accept": "*/*"}),
        )

    # -- statuses and deletions ----------------------------------------------------------------------------------

    def list_statuses(self):
        if not self.board_id:
            return []
        columns = (self.board_config().get("columnConfig") or {}).get("columns") or []
        statuses = {str(s.get("id")): s for s in self.client.get_json("/rest/api/3/status") or [] if s.get("id")}
        result = []
        listed = set()
        for column in columns:
            for ref in column.get("statuses") or []:
                status_id = str(ref.get("id") or "")
                if not status_id or status_id in listed:
                    continue
                listed.add(status_id)
                status = statuses.get(status_id) or {"id": status_id, "name": column.get("name") or status_id}
                result.append(
                    ExternalStatus(
                        external_id=status_id,
                        name=str(status.get("name") or status_id),
                        category=map_status_category(status),
                    )
                )
        return result

    def list_external_ids(self):
        """Ids of the board's issues (and of the epics imported by reference), at most every
        :data:`DELETION_CHECK_MINUTES`; None when not due or the board is too large to list."""
        if not self._ids_due:
            return None
        ids = set()
        token = None
        jql = f"({self.jql_filter}) ORDER BY key ASC" if self.jql_filter else "ORDER BY key ASC"
        for _ in range(MAX_ID_PAGES):
            page = self.list_board_issues(jql, token)
            ids |= {str(i["id"]) for i in (page or {}).get("issues") or [] if i.get("id")}
            token = None if (page or {}).get("isLast") else (page or {}).get("nextPageToken")
            if not token:
                return ids | set(self._epics or {})
        logger.info("Jira deletion check skipped: board %s has too many issues", self.board_id)
        return None
