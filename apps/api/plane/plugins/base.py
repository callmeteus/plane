# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The plugin contract: :class:`Plugin` (the manifest + hooks), :class:`SettingField` (settings schemas),
:class:`Option` (select options) and the errors hooks raise.

A plugin's ``plugin.py`` defines exactly one :class:`Plugin` subclass; ``plane.plugins.registry`` finds it.
See ``plane/plugins/README.md`` for a complete example.
"""

# Python imports
from dataclasses import dataclass, field
from typing import Any, Optional

CAPABILITY_IMPORTER = "importer"
CAPABILITIES = (CAPABILITY_IMPORTER,)

KIND_TEXT = "text"
KIND_SECRET = "secret"
KIND_URL = "url"
KIND_EMAIL = "email"
KIND_SELECT = "select"
KIND_BOOLEAN = "boolean"
KIND_NUMBER = "number"
# Project settings only: rendered by the status mapping component ({external status id: Plane state id})
KIND_STATUS_MAP = "status_map"
FIELD_KINDS = (KIND_TEXT, KIND_SECRET, KIND_URL, KIND_EMAIL, KIND_SELECT, KIND_BOOLEAN, KIND_NUMBER, KIND_STATUS_MAP)


class PluginError(Exception):
    """A hook failed with a message that can be shown to the user (it must not contain secrets)."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.message = str(message)
        self.code = code


class PluginValidationError(PluginError):
    """Settings are invalid or the connection test failed. ``field``: the settings key at fault, if any."""

    def __init__(self, message, field=None, code=None):
        super().__init__(message, code=code)
        self.field = field


class PluginAuthError(PluginError):
    """The external service rejected the credentials (401/403). The link is marked ``error`` until fixed."""


class PluginRateLimitError(PluginError):
    """The external service kept answering 429 after the retries. The run stops and resumes on the next one."""


@dataclass(frozen=True)
class Option:
    """One choice of a select (static in :attr:`SettingField.options`, or returned by :meth:`Plugin.list_options`)."""

    value: str
    label: str
    description: str = ""

    def as_dict(self):
        return {"value": str(self.value), "label": self.label, "description": self.description}


@dataclass(frozen=True)
class SettingField:
    """One settings field. The web app renders a form from the schema, so a plugin needs no frontend code.

    - ``key``: the settings key (``[a-z][a-z0-9_]*``).
    - ``kind``: one of :data:`FIELD_KINDS`. ``secret`` values are stored encrypted and never sent to the browser.
    - ``label`` / ``hint``: English text. The web app shows the translation of
      ``plugins.<plugin_id>.fields.<key>.label`` / ``.hint`` when the locale has it, else this text.
    - ``options``: static choices of a ``select``. ``options_source``: dynamic choices, resolved by
      :meth:`Plugin.list_options` with the workspace settings and the current values of ``depends_on`` fields.
    - ``default``: used when the value is missing. ``min_value`` / ``max_value``: bounds of a ``number``.
    """

    key: str
    kind: str
    label: str
    hint: str = ""
    required: bool = False
    default: Any = None
    placeholder: str = ""
    options: tuple = ()
    options_source: Optional[str] = None
    depends_on: tuple = ()
    min_value: Optional[int] = None
    max_value: Optional[int] = None

    def as_dict(self):
        return {
            "key": self.key,
            "kind": self.kind,
            "label": self.label,
            "hint": self.hint,
            "required": self.required,
            "default": self.default,
            "placeholder": self.placeholder,
            "options": [option.as_dict() for option in self.options],
            "options_source": self.options_source,
            "depends_on": list(self.depends_on),
            "min_value": self.min_value,
            "max_value": self.max_value,
        }


@dataclass
class PluginContext:
    """What a hook gets: the plugin, the workspace (and project, for project hooks) and their settings.

    ``workspace_settings`` and ``instance_settings`` are decrypted with their schema defaults filled in;
    ``project_settings`` are the link's stored values. :meth:`setting` resolves a key across the levels.
    """

    plugin: "Plugin"
    workspace: Any
    workspace_settings: dict
    project: Any = None
    project_settings: dict = field(default_factory=dict)
    # set in God Mode (``InstancePlugin.settings``); {} for contexts built without them (code defaults apply)
    instance_settings: dict = field(default_factory=dict)

    def setting(self, key, default=None):
        """The first non-empty value of ``key``: project link setting > workspace setting > instance setting >
        ``default``."""
        for values in (self.project_settings, self.workspace_settings, self.instance_settings):
            value = (values or {}).get(key)
            if value is not None and value != "":
                return value
        return default


class Plugin:
    """Base class of a plugin manifest. Subclass it in ``plane/plugins/<id>/plugin.py``.

    Class attributes:

    - ``id``: the package name (``[a-z][a-z0-9_]*``); ``name``, ``description``, ``version``.
    - ``icon``: the icon the web app shows (a key of the web plugin registry, ``apps/web/plugins``; falls back to a
      generic icon).
    - ``capabilities``: e.g. ``("importer",)``.
    - ``workspace_settings_schema`` / ``project_settings_schema``: lists of :class:`SettingField`.
      Importers also get the framework's link fields (``status_map``, ``epic_mode``, ``archive_deleted``,
      ``sync_interval_minutes``) appended to the project schema (see :meth:`get_project_settings_schema`).
    - ``instance_settings_schema``: optional :class:`SettingField` list an instance admin fills in God Mode
      (no ``status_map``, no ``options_source``). Importers also get the framework's instance options
      (``default_sync_interval_minutes``, ``import_attachments``, ``max_attachment_size_mb``, ``import_comments``;
      see :meth:`get_instance_settings_schema`).
    - ``imports``: what the plugin brings into Plane, as short English phrases (shown in God Mode, e.g.
      ``("Issues", "Comments")``).
    - ``importer_class``: the :class:`plane.plugins.importer.Importer` subclass (importer capability).
    - ``hidden``: only listed when ``DEBUG`` or ``PLANE_PLUGINS_SHOW_HIDDEN=1`` (test/example plugins).
    - ``external_name``: what imported items are called in the source (e.g. "issue"), used in messages.
    """

    id: str = ""
    name: str = ""
    description: str = ""
    version: str = "0.1.0"
    icon: str = ""
    capabilities: tuple = ()
    workspace_settings_schema: list = []
    project_settings_schema: list = []
    instance_settings_schema: list = []
    imports: tuple = ()
    importer_class = None
    hidden: bool = False
    external_name: str = "item"

    # ----------------------------------------------------------------------------------------------------------
    # Hooks
    # ----------------------------------------------------------------------------------------------------------

    def validate_workspace_settings(self, context: PluginContext) -> Optional[str]:
        """Test the connection with ``context.workspace_settings`` (decrypted). Return a short success message
        (e.g. "Connected as Jane") or None; raise :class:`PluginValidationError` / :class:`PluginAuthError`."""
        return None

    def validate_project_settings(self, context: PluginContext) -> None:
        """Check ``context.project_settings`` against the external service (e.g. the board exists). Raise
        :class:`PluginValidationError` when invalid. Called when a project admin saves the link."""
        return None

    def list_options(self, source: str, context: PluginContext, query: str = "", params: Optional[dict] = None):
        """Choices of a select whose ``options_source`` is ``source`` (e.g. "boards"): a list of :class:`Option`.
        ``query``: what the user typed; ``params``: the current values of the field's ``depends_on`` fields."""
        raise PluginValidationError(f"Unknown option source: {source}")

    def get_importer(self, context: PluginContext):
        """The importer of a project link (importer capability). Defaults to ``importer_class(context)``."""
        if self.importer_class is None:
            raise PluginError("This plugin does not import.")
        return self.importer_class(context)

    # ----------------------------------------------------------------------------------------------------------
    # Helpers (not meant to be overridden)
    # ----------------------------------------------------------------------------------------------------------

    @property
    def is_importer(self):
        return CAPABILITY_IMPORTER in self.capabilities

    def get_workspace_settings_schema(self):
        return list(self.workspace_settings_schema)

    def get_instance_settings_schema(self):
        fields = list(self.instance_settings_schema)
        if self.is_importer:
            from plane.plugins.importer.base import importer_instance_fields

            own = {f.key for f in fields}
            fields += [f for f in importer_instance_fields() if f.key not in own]
        return fields

    def get_project_settings_schema(self):
        fields = list(self.project_settings_schema)
        if self.is_importer:
            from plane.plugins.importer.base import importer_link_fields

            own = {f.key for f in fields}
            fields += [f for f in importer_link_fields() if f.key not in own]
        return fields

    def manifest(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "icon": self.icon or self.id,
            "capabilities": list(self.capabilities),
            "imports": list(self.imports),
            "instance_settings_schema": [f.as_dict() for f in self.get_instance_settings_schema()],
            "workspace_settings_schema": [f.as_dict() for f in self.get_workspace_settings_schema()],
            "project_settings_schema": [f.as_dict() for f in self.get_project_settings_schema()],
        }
