# Plugins (API)

A plugin adds an integration to Plane: today, **importers** that continuously import work items from another tool
(Jira, ClickUp, ...) into a project. One-way: changes made in Plane are never sent back.

```
plane/plugins/
  base.py           Plugin, SettingField, Option, PluginContext, errors        ← the contract
  registry.py       get_plugin(id), all_plugins(), activation checks
  discovery.py      which plugin packages are installed (used by the settings)
  config.py         settings validation, encryption of secrets, masking
  http.py           PluginHTTPClient: SSRF-safe requests, retries, Retry-After
  importer/
    base.py         Importer, ExternalItem, ExternalComment, ExternalAttachment, ExternalSprint, ...
    engine.py       the import pipeline (sync_link)
  tasks.py          Celery: scheduler (every 5 min), per-link sync with a heartbeat lock, run purge
  views.py urls.py  the API (instance / workspace / project)
  example/          built-in example plugin (hidden outside DEBUG), used by the tests
  clickup/          ClickUp importer (a ClickUp List → a project; see clickup/importer.py for the mapping)
  jira/             Jira Cloud importer (a board → a project; see jira/importer.py)
  <your_plugin>/    ← a plugin
```

## Lifecycle

1. **Installed**: the package exists in `plane/plugins/<id>/` and is listed in `PLANE_PLUGINS` (env, comma separated
   ids; unset or `*` = every bundled plugin). The settings add `plane.plugins.<id>` to `INSTALLED_APPS` and
   `plane.plugins.<id>.tasks` (when `tasks.py` exists) to `CELERY_IMPORTS`.
2. **Enabled for the instance**: an instance admin turns it on in God Mode → Plugins (`InstancePlugin`) and, with
   **Configure** (`/plugins/<id>`), sets its instance options and sees which workspaces use it.
3. **Enabled for a workspace**: a workspace admin fills in the workspace settings (one token per workspace per
   plugin) in Settings → Integrations and turns it on (`WorkspacePlugin`, secrets encrypted).
4. **Linked to a project**: a project admin picks e.g. the board, maps statuses and saves in Project settings →
   Integrations (`ProjectPluginLink`). The first import starts right away; then the scheduler syncs the link every
   `sync_interval_minutes` (empty = the instance's `default_sync_interval_minutes`, default 15; minimum 5).

Hidden plugins (`hidden = True`, like `example`) are only listed when `DEBUG` or `PLANE_PLUGINS_SHOW_HIDDEN=1`.

## Writing a plugin

A plugin is a Django app package with an `apps.py` and a `plugin.py`:

```
plane/plugins/acme/
  __init__.py
  apps.py        AppConfig, label "plugin_acme"
  plugin.py      exactly one Plugin subclass (id == package name)
  importer.py    the Importer subclass
  tasks.py       optional: the plugin's own Celery tasks (registered automatically)
```

Rules:

- `id` matches the package name (`[a-z][a-z0-9_]*`); the app label is `plugin_<id>`.
- No models of its own unless really needed (use the framework's `ExternalObjectMap`, link `settings` and `cursor`).
  If you add models, generate the migration with `uv run python manage.py makemigrations plugin_<id> -n <name>`.
- Never log or return secrets. Raise `PluginError` subclasses with user-facing messages (no tokens in them).
- Use `PluginHTTPClient` for every HTTP call (SSRF protection, 429/5xx retries, 401/403 → `PluginAuthError`). A
  self-hosted service on a private network must be allowed with `WEBHOOK_ALLOWED_HOSTS` / `WEBHOOK_ALLOWED_IPS`.
- Redirects are followed by the client, every hop SSRF-checked again (at most 5). Credentials stay on the origin
  (scheme, host, port) of the requested URL: once a redirect leaves it (e.g. an attachment URL redirected to S3),
  `Authorization`, `Proxy-Authorization`, `Cookie` and the client's `sensitive_headers` are dropped for the rest of
  the chain. A credential in another header must be declared: `class AcmeClient(PluginHTTPClient):
sensitive_headers = ("X-Api-Key",)`.

### Complete minimal example

`apps.py`:

```python
from django.apps import AppConfig


class AcmePluginConfig(AppConfig):
    name = "plane.plugins.acme"
    label = "plugin_acme"
    verbose_name = "Acme"
```

`plugin.py`:

```python
from plane.plugins.base import (
    CAPABILITY_IMPORTER, KIND_NUMBER, KIND_SECRET, KIND_SELECT, KIND_URL, Option, Plugin, PluginValidationError,
    SettingField,
)
from .importer import AcmeImporter, acme_client


class AcmePlugin(Plugin):
    id = "acme"
    name = "Acme"
    description = "Import tasks from Acme boards."
    version = "1.0.0"
    icon = "acme"                      # key of the web plugin registry (apps/web/plugins); generic icon otherwise
    capabilities = (CAPABILITY_IMPORTER,)
    importer_class = AcmeImporter
    external_name = "task"
    imports = ("Tasks", "Comments", "Attachments")   # shown in God Mode → Plugins → Acme → About

    # Instance (God Mode), optional. Importers also get the framework's instance options (see below).
    instance_settings_schema = [
        SettingField(key="page_size", kind=KIND_NUMBER, label="Tasks per request", default=100, min_value=10,
                     max_value=500),
    ]

    # Workspace: one token per workspace. Secrets are encrypted and never sent to the browser.
    workspace_settings_schema = [
        SettingField(key="base_url", kind=KIND_URL, label="Acme URL", required=True,
                     placeholder="https://yourcompany.acme.com"),
        SettingField(key="api_token", kind=KIND_SECRET, label="API token", required=True,
                     hint="Create one in Acme → Profile → API tokens."),
    ]
    # Project link. Importers also get status_map, create_states, epic_mode, archive_deleted and sync_interval_minutes.
    project_settings_schema = [
        SettingField(key="board", kind=KIND_SELECT, label="Board", required=True, options_source="boards"),
    ]

    def validate_workspace_settings(self, context):
        me = acme_client(context.workspace_settings).get_json("/api/me")   # raises PluginAuthError on 401/403
        return f"Connected as {me['name']}."

    def validate_project_settings(self, context):
        board = context.project_settings.get("board")
        if not board:
            raise PluginValidationError("Pick a board.", field="board")

    def list_options(self, source, context, query="", params=None):
        if source != "boards":
            return super().list_options(source, context, query, params)
        boards = acme_client(context.workspace_settings).get_json("/api/boards", params={"q": query})
        return [Option(value=str(b["id"]), label=b["name"]) for b in boards]
```

`importer.py`:

```python
from plane.plugins.http import PluginHTTPClient
from plane.plugins.importer import (
    ChangeBatch, ExternalAttachment, ExternalComment, ExternalItem, ExternalSprint, ExternalStatus, Importer,
)


def acme_client(workspace_settings):
    return PluginHTTPClient(
        workspace_settings["base_url"], headers={"Authorization": f"Bearer {workspace_settings['api_token']}"}
    )


class AcmeImporter(Importer):
    def __init__(self, context):
        super().__init__(context)
        self.client = acme_client(self.workspace_settings)
        self.board = self.project_settings["board"]

    def fetch_changes(self, cursor):
        # cursor = {} on the first run (full import); then whatever this method returned last time
        page = self.client.get_json(
            f"/api/boards/{self.board}/tasks",
            params={
                "updated_since": cursor.get("since"),
                "page_token": cursor.get("page_token"),
                # project link > workspace > instance (God Mode) > code default
                "limit": self.context.setting("page_size", 100),
            },
        )
        items = [self._item(task) for task in page["tasks"]]
        if page.get("next_page_token"):
            return ChangeBatch(items, {"since": cursor.get("since"), "page_token": page["next_page_token"]},
                               has_more=True)
        newest = max([cursor.get("since") or ""] + [t["updated_at"] for t in page["tasks"]])
        return ChangeBatch(items, {"since": newest}, has_more=False)

    def _item(self, task):
        return ExternalItem(
            external_id=str(task["id"]), key=task["key"], url=task["url"], title=task["title"],
            description_html=task["description_html"],
            status_id=str(task["status"]["id"]), status_name=task["status"]["name"],
            status_category={"todo": "unstarted", "doing": "started", "done": "completed"}.get(
                task["status"]["category"], ""),
            priority={"P1": "urgent", "P2": "high", "P3": "medium", "P4": "low"}.get(task["priority"], "none"),
            assignee_emails=[a["email"] for a in task["assignees"]],
            reporter_email=task["reporter"]["email"], reporter_name=task["reporter"]["name"],
            labels=task["tags"], parent_external_id=task.get("parent_id"), epic_external_id=task.get("epic_id"),
            is_epic=task["type"] == "epic",
            sprint=ExternalSprint(str(task["sprint"]["id"]), task["sprint"]["name"], task["sprint"]["start"],
                                  task["sprint"]["end"]) if task.get("sprint") else None,
            updated_at=task["updated_at"], start_date=task.get("start_date"), due_date=task.get("due_date"),
            comments=None,      # None → fetch_comments(item) is called when the item changed
            attachments=[
                ExternalAttachment(
                    external_id=str(f["id"]), filename=f["name"], size=f["size"], mime_type=f["mime"],
                    download=lambda url=f["url"]: self.client.download(url, self.attachment_max_bytes),
                )
                for f in task["files"]
            ],
        )

    def fetch_comments(self, item):
        rows = self.client.get_json(f"/api/tasks/{item.external_id}/comments")
        return [ExternalComment(str(c["id"]), c["html"], c["author"]["email"], c["author"]["name"]) for c in rows]

    def list_statuses(self):
        rows = self.client.get_json(f"/api/boards/{self.board}/statuses")
        # in the board's order: the states created from them (create_states) keep it
        return [ExternalStatus(str(s["id"]), s["name"], s["category"]) for s in rows]

    def list_external_ids(self):
        return None   # or every task id of the board, to archive tasks deleted in Acme (archive_deleted)
```

That's all: the web app renders the forms from the schemas, the status mapping from `list_statuses()`, and the
framework does the rest. Optional web extras (icon, custom field controls) are described in
`apps/web/plugins/README.md`.

## The contract

### `Plugin` (`plane/plugins/base.py`)

| Attribute / hook                                                       | Meaning                                                                                                           |
| ---------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `id`, `name`, `description`, `version`, `icon`                         | Manifest. `icon`: key of the web and God Mode icon registries (see `apps/web/plugins/README.md`).                 |
| `capabilities`                                                         | `("importer",)` today.                                                                                            |
| `workspace_settings_schema`, `project_settings_schema`                 | Lists of `SettingField`.                                                                                          |
| `instance_settings_schema`                                             | Optional `SettingField` list set in God Mode (no `status_map`, no `options_source`). Importers get more below.    |
| `imports`                                                              | What the plugin brings into Plane, short English phrases (God Mode → About).                                      |
| `importer_class`                                                       | `Importer` subclass (importer capability).                                                                        |
| `hidden`                                                               | Only listed when `DEBUG` / `PLANE_PLUGINS_SHOW_HIDDEN=1`.                                                         |
| `validate_workspace_settings(context) -> str \| None`                  | Connection test ("Test connection"). Return a success message; raise `PluginValidationError` / `PluginAuthError`. |
| `validate_project_settings(context) -> None`                           | Called when a project admin saves the link; raise `PluginValidationError(message, field=...)`.                    |
| `list_options(source, context, query="", params=None) -> list[Option]` | Dynamic select choices (`SettingField.options_source`); `params` = current values of the field's `depends_on`.    |
| `get_importer(context) -> Importer`                                    | Defaults to `importer_class(context)`.                                                                            |

`PluginContext`: `plugin`, `workspace`, `workspace_settings` (decrypted, defaults filled), `project`,
`project_settings` (the link settings), `instance_settings` (God Mode options, decrypted, defaults filled; `{}` when
a context is built without them). `context.setting(key, default=None)` returns the first non-empty value of `key`
with this precedence: **project link setting > workspace setting > instance setting > `default`** (the code default).

### Instance options (God Mode)

Instance admins set them in God Mode → Plugins → **Configure** (`InstancePlugin.settings`, secrets encrypted and
masked like workspace settings). Every importer gets these framework options (appended to its
`instance_settings_schema`, like the link fields of the project schema), and the engine applies them:

| Key                             | Kind    | Default | Effect                                                                                    |
| ------------------------------- | ------- | ------- | ----------------------------------------------------------------------------------------- |
| `default_sync_interval_minutes` | number  | 15      | Sync interval of links that don't set their own `sync_interval_minutes` (min 5).          |
| `import_comments`               | boolean | true    | Off: comments are not imported (`fetch_comments` isn't called); imported ones stay.       |
| `import_attachments`            | boolean | true    | Off: attachments are not imported (`fetch_attachments` isn't called); imported ones stay. |
| `max_attachment_size_mb`        | number  | 25      | Larger files are skipped with a warning (1–100). `Importer.attachment_max_bytes`.         |

Pass `self.attachment_max_bytes` to `PluginHTTPClient.download(url, max_bytes)` so a download stops at the same
limit.

### `SettingField`

`SettingField(key, kind, label, hint="", required=False, default=None, placeholder="", options=(),
options_source=None, depends_on=(), min_value=None, max_value=None)`

- `kind`: `text`, `secret`, `url`, `email`, `select`, `boolean`, `number`, `status_map` (project only).
- `label` / `hint` are English. The web app shows `plugin_catalog.<id>.fields.<key>.label` / `.hint` (and
  `plugin_catalog.<id>.name` / `.description`, `.fields.<key>.options.<value>`) when the locale has the key, so
  translations live in `packages/i18n/src/locales/*/integration.json` and are optional.
- Secrets: stored with `encrypt_data`; the API returns `••••••••` (and `secrets_set`); sending the mask back keeps the
  stored secret, `""` clears it.

### `Importer` (`plane/plugins/importer/base.py`)

| Method                                                                | Meaning                                                                                                                                                                                                                                                                                                                                |
| --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fetch_changes(cursor: dict) -> ChangeBatch(items, cursor, has_more)` | **Required.** Changes since `cursor` (`{}` = full import), one page per call. Keys starting with `_` are reserved for the framework. A plain `(items, cursor)` tuple is accepted (no more pages).                                                                                                                                      |
| `fetch_items(external_ids: list[str]) -> list[ExternalItem]`          | Optional. The current items of these ids (≤ 100 per call), to retry items that failed to import in an earlier run. Leave out ids that no longer exist (they are dropped from the retry); extra items (e.g. their epics) may be returned. Without it, a failed item is only imported again when it changes in the source.               |
| `fetch_comments(item) -> list[ExternalComment]`                       | When an item has `comments=None` and changed.                                                                                                                                                                                                                                                                                          |
| `fetch_attachments(item) -> list[ExternalAttachment]`                 | When an item has `attachments=None` and changed.                                                                                                                                                                                                                                                                                       |
| `fetch_development(item) -> list[ExternalDevelopmentLink] \| None`    | Optional. Pull requests, branches and commits of an item that came with `development=None`, for every item of a page when the link option `import_development` is on. The list is complete (links imported earlier and missing from it are removed). Raise `PluginError` when unreadable (code `DEVELOPMENT_PARTIAL`: this item only). |
| `list_statuses() -> list[ExternalStatus]`                             | In the board's order, for the status mapping UI and the link option `create_states` (the missing states are created from it at the start of each run). `ExternalStatus.external_id` is the `status_id` of the items; `category` is the group of the state created for it.                                                              |
| `list_users() -> list[ExternalUser]`                                  | Informational (matching is by email).                                                                                                                                                                                                                                                                                                  |
| `list_external_ids() -> set[str] \| None`                             | Every id that still exists (archives deleted items when `archive_deleted`).                                                                                                                                                                                                                                                            |

`ExternalItem(external_id, title, key="", url="", description_html="", status_id="", status_name="",
status_category="", priority="none", assignee_emails=[], reporter_email="", reporter_name="", labels=[],
parent_external_id=None, epic_external_id=None, is_epic=False, sprint=None, created_at=None, updated_at=None,
start_date=None, due_date=None, estimate=None, comments=None, attachments=None, is_deleted=False,
warnings=[], inline_images=[], people=[], development=None)`

- `warnings`: messages about the item added to the run's warnings (e.g. an assignee whose email is hidden).
- `inline_images`: the `ExternalAttachment` of each `inline_image_html(external_id, width=None, height=None)`
  placeholder in `description_html` (a block element; `ExternalComment.inline_images` for comments). The framework
  uploads them as editor images; see "Inline images" below.
- `people`: `ExternalUser(external_id, email, name, avatar_url="", is_bot=False, is_active=True)` seen on the item
  (assignee, reporter, comment authors), for the link option `create_members`.
- `development`: `ExternalDevelopmentLink(kind, repository, external_id, url="", title="", state="", author_login="",
author_avatar_url="", occurred_at=None, provider="", metadata={})` list (`kind`: `pull_request | branch | commit`;
  `repository`: `owner/repo`; `external_id`: PR number / branch name / commit sha); None = ask `fetch_development`.
- `priority`: `urgent | high | medium | low | none`. `status_category`: a Plane state group (`backlog`,
  `unstarted`, `started`, `completed`, `cancelled`), used when the status is not mapped.
- `ExternalSprint(external_id, name, start_date=None, end_date=None, state="")`
- `ExternalComment(external_id, body_html, author_email="", author_name="", created_at=None, updated_at=None)`
- `ExternalAttachment(external_id, filename, size=0, mime_type="application/octet-stream", download=None)` —
  `download()` returns bytes; use `PluginHTTPClient.download(url, max_bytes)`.

## What the framework does (`importer/engine.py`)

- **Idempotent upserts**: every imported object is recorded in `ExternalObjectMap` (project, plugin, kind
  `work_item | comment | cycle | module | label | attachment`, external id → Plane id, key, url, content hash).
  Unchanged items (same hash) are skipped. An object deleted in Plane is **not** recreated. Unlinking keeps the map,
  so linking again does not duplicate anything.
- **Same path as the app**: work items are created/updated with `IssueCreateSerializer` and queue `issue_activity`
  and `model_activity`, so activity, notifications, webhooks and automations work. The actor is the workspace's
  bot user of the plugin (`get_plugin_bot`, username `plugin_<id>_bot_<workspace_id>`, display name = plugin name,
  never a workspace/project member). The first full import sends no notifications.
- **Marked as imported**: activities carry `{"plugin_id", "plugin_name", "url"}` (shown as "via <plugin>"), and the
  automation events they emit have `origin="integration"` (depth 0): automation rules react to imported changes like
  to a user's change; the event's actor is the bot.
- **Status → state**: link `status_map` (external status id or name → state id) → the state created for the status
  (`State.external_source` = plugin id, `external_id` = status id) → state with the same name → first state of the
  `status_category` group → project default state (with a warning in the run). Triage states are never picked by
  name or group.
- **States** (link option `create_states`, default on; links saved before it existed count as on; importers with
  `list_statuses`): at the start of each run, the statuses of `list_statuses()`, in the board's order, become
  project states, so a board with "In review", "QA", "Blocked" keeps those columns instead of being squashed into
  the default states. For each status the `status_map` does not map: the state created for it earlier; else a
  non-triage state with the same name (case-insensitive), adopted (its `external_source` / `external_id` are set
  when empty; a state imported from another source is only used by name); else a new state in the group of the
  status' `category` (`unstarted` when unknown), with that group's color, after the project's last state. A same-name
  state that is triage or already belongs to another status of the plugin → the new state is named "Name (Acme)".
  A state created for a status and deleted in Plane is **not** recreated. When the source renames a status (the
  last names are kept in the cursor, `_status_names`), its state is renamed unless another state has the name
  (warning). The run counts `states_created` / `states_updated` in its details and lists the created states in a
  warning. Listing the statuses or creating a state failing is a warning: the run goes on with the states there
  are.
- **Existing imports pick up new states**: when a run creates states and the link already has imported work items,
  the cursor goes back to a full import (`{}` for `fetch_changes`; the reserved keys such as `_retry` and
  `_pending_parents` are kept) and `_refresh_states` lists the new state ids. During that pass (paced by
  `MAX_BATCHES_PER_RUN` / `has_more` like any import, so it can take a few syncs) an item whose content did not
  change only gets its state re-resolved, and moves only when it now resolves to one of the new states (no
  notification, counted as `states_reresolved`); changed items are updated as usual. The entry is dropped when the
  pass reaches the end.
- **People**: assignees and comment authors are matched by email to active workspace members; assignees must also be
  project members (Member or above). Unmatched people are left out with a warning. Work items are created by the
  bot; the reporter is written in a footer of the description ("Imported from Acme KEY-1 · Reporter: Jane").
- **Labels** are created in the project by name. **Sprints** become cycles (created/updated by external id; an item
  leaving the sprint leaves the imported cycle). **Epics** become parent work items (`epic_mode="parent"`, default:
  an item's `epic_external_id` is its parent when it has no `parent_external_id`) or modules (`"module"`).
- **Parents** are resolved after each page (two passes); a parent not imported yet waits in the cursor
  (`_pending_parents`) and is set when it arrives.
- **Comments**: created/updated by external id; authored by the matched member, else by the bot with an
  "Author (via Acme):" heading. Skipped when the instance option `import_comments` is off.
- **Attachments**: downloaded and stored like uploaded attachments (`FileAsset`, issue attachment entity,
  `S3Storage.upload_file`); larger than the instance option `max_attachment_size_mb` (default 25 MB) → skipped with
  a warning. A type not in `ATTACHMENT_MIME_TYPES` is stored with the type guessed from the file name, else as
  `application/octet-stream` (skipped only when neither is accepted). Skipped entirely when the instance option
  `import_attachments` is off.
- **Inline images**: each `inline_image_html` placeholder of a description / comment becomes an editor image
  (`<image-component src="<asset id>">`, a `FileAsset` of entity `ISSUE_DESCRIPTION` / `COMMENT_DESCRIPTION`
  linked to the work item / comment). JPEG, PNG, GIF and WebP only (what the editor's upload accepts), within
  `max_attachment_size_mb` and when `import_attachments` is on; otherwise a `[Image: name]` line (with a warning when
  the download failed or the file is too large). Mapped as `attachment` `inline:item:<item id>:<file id>` /
  `inline:comment:<comment id>:<file id>`, so a re-import reuses the asset (and one deleted in Plane is not recreated); a
  file that is both an inline image and an attachment is downloaded once per item.
- **Development** (link option `import_development`, default on, importers with `fetch_development`): every item of
  a page gets its pull requests, branches and commits as `IssueDevelopmentLink` rows (the work item's Development
  panel, shown as soon as a work item has links, with or without a GitHub installation), `metadata.source` = the
  plugin id. The key is the GitHub integration's (issue, kind, repository, external id): a link created by the
  GitHub integration (it has a `repository`) is never duplicated, only its empty fields are filled
  (`metadata.also_in` lists the plugin), and it is never removed by the import. Imported links missing from a later
  list are removed. A `PluginError` while reading them is a warning and stops reading them for the rest of the run.
  No automation events are emitted for imported links.
- **Members** (link option `create_members`, stored `true`; only a workspace admin can turn it on, see the API
  section): before each page, the `people` of its items with a visible email get a Plane account when they have
  none (like an invited user: random password with `is_password_autoset`, the source's name and avatar URL), an
  active workspace membership (Member) when they have none and a project membership (Member, Guest for workspace
  guests) when they have none. Existing roles are never changed, deactivated users and memberships are left alone,
  bots, inactive people and no-reply addresses are skipped (`plane/plugins/importer/people.py`). The run lists who
  was added (warnings) and counts it in its details (`users_created`, `workspace_members_added`,
  `project_members_added`).
- **Deletions**: `is_deleted=True` items and mapped items missing from `list_external_ids()` are archived when the
  link's `archive_deleted` is on (default off).
- **Fields overwritten**: one-way sync, so an imported field changed in Plane is overwritten the next time the item
  changes in the source (only the fields that differ are written).
- **Failed items are retried**: an item whose import fails is kept in the cursor (`_retry`: external id → failed
  attempts), because its page's cursor still moves on. The next run calls `fetch_items` for them (batches of 100, up
  to 200 per run) and imports them before the new changes. An id leaves `_retry` when it is imported, when
  `fetch_items` doesn't return it (deleted in the source), or after 3 failed attempts (warning "Gave up on KEY after
  3 attempts"). Importers without `fetch_items` keep the old behavior (imported again when the item changes), with a
  warning in the run listing those ids.
- **Runs**: each sync writes a `PluginSyncRun` (status `success | partial | error | skipped`, counts, capped errors
  and warnings, details). Errors of one item don't stop the run (`partial`). `PluginAuthError` stops it and marks the
  link `error` ("check the credentials"). Runs are kept 30 days.
- **Paging & cursor**: up to 20 pages per run; the cursor is saved after every page, so an interrupted import
  resumes. When pages remain, the link is due again at once (next scheduler tick).
- **Scheduling & locking**: `schedule_plugin_syncs` (beat, every 5 minutes) queues `sync_project_plugin` for due
  links of instance- and workspace-enabled plugins and pushes `next_sync_at` forward; each run holds
  `cache.add("plugin_sync_lock:<link>", <run token>)`, so runs of a link never overlap. "Sync now" queues a run
  (409 while one is running).
- **Worker restarts**: the lock expires after 5 minutes and the run extends it while it makes progress (heartbeat
  before every page, item, retry chunk and file download, at most every 30 s). A worker killed mid-sync (every
  release recreates it) stops extending it, so within minutes the scheduler closes its run as `error`
  ("Interrupted (the worker restarted …)"), resets the link from `syncing` and queues it again in the same tick; a
  run started by "sync now" closes such leftover runs of its link itself. The task is acked early on purpose
  (`acks_late` would redeliver runs longer than RabbitMQ's 30-minute `consumer_timeout` in a loop); the next run
  continues from the cursor. A run that stalled past its lock while another run took over stops at its next
  heartbeat (`error`) and leaves the link alone.

## API

| Endpoint                                                                                                                            | Who                                                           |
| ----------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `GET /api/instances/plugins/`, `GET /api/instances/plugins/<id>/` (manifest + instance options, secrets masked + `secrets_set`)     | Instance admins                                               |
| `PATCH /api/instances/plugins/<id>/ {is_enabled?, settings?}` (the mask keeps a stored secret, `""` clears it)                      | Instance admins                                               |
| `GET /api/instances/plugins/<id>/workspaces/` (every workspace: enabled, configured, last test, linked projects, last sync, errors) | Instance admins                                               |
| `GET /api/workspaces/<slug>/plugins/`, `GET .../plugins/<id>/`                                                                      | Workspace Admin/Member (secrets masked)                       |
| `PATCH .../plugins/<id>/ {is_enabled?, settings?}`, `POST .../plugins/<id>/test/ {settings?}`                                       | Workspace admins                                              |
| `GET .../plugins/<id>/options/<source>/?q=&<depends_on>=`                                                                           | Workspace Admin/Member                                        |
| `GET /api/workspaces/<slug>/projects/<pid>/plugins/`, `GET .../plugins/<id>/`, `GET .../statuses/`, `GET .../runs/?page=&per_page=` | Project Admin/Member                                          |
| `PUT .../plugins/<id>/ {is_enabled?, settings}`, `DELETE .../plugins/<id>/`, `POST .../sync/`                                       | Project admins (and workspace admins who are project members) |

The workspaces overview returns, per workspace: `slug`, `name`, `is_enabled`, `is_configured` (required workspace
settings present), `last_test` (`{ok, message, tested_at}` of the last "Test connection", stored on
`WorkspacePlugin`, or `null`), `linked_projects`, `last_sync_at` / `last_sync_status` (the link synced most
recently) and `errors_24h` (sync runs of the last 24 hours that ended `error` or `partial`). Workspaces that use the
plugin come first.

Project link option `create_members` (when the plugin's project schema has it, e.g. `create_members_field()`):
always stored as a boolean; a project admin who is not a workspace admin can't turn it on (it keeps its stored
value, off for a new link), and an old link that never stored it reads as off.

Work item detail (`GET .../issues/<id>/`) returns `external_source: {plugin, plugin_name, key, url}` for imported
work items (`null` otherwise).

## Celery

The worker only registers tasks from `CELERY_IMPORTS` and autodiscovered `tasks.py`. The settings add
`plane.plugins.tasks` and every installed plugin's `plane.plugins.<id>.tasks`;
`plane/tests/unit/plugins/test_registry.py` fails when a plugin task module or a beat entry is not registered.
Plugins don't add beat entries: the framework's scheduler runs their importers.

## Tests

The `example` plugin imports items described in its `data` setting (see `example/importer.py`) and is what the
framework tests use (`plane/tests/unit/plugins/`, `plane/tests/contract/app/test_plugins_app.py`). A new plugin needs
its own tests with the external API mocked (e.g. patch `PluginHTTPClient._send` or the client methods).
