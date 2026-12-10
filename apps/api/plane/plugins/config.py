# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin settings: validation against a schema, encryption of secrets and what the browser sees.

Stored settings (``WorkspacePlugin.settings`` / ``ProjectPluginLink.settings``) hold ``secret`` fields encrypted
with ``plane.license.utils.encryption``. The browser gets :data:`SECRET_MASK` for a secret that is set (or "")
plus ``secrets_set``; sending the mask back keeps the stored secret, sending "" clears it.
"""

# Python imports
import re
from urllib.parse import urlparse

# Module imports
from plane.license.utils.encryption import decrypt_data, encrypt_data
from plane.plugins.base import (
    KIND_BOOLEAN,
    KIND_EMAIL,
    KIND_NUMBER,
    KIND_SECRET,
    KIND_SELECT,
    KIND_STATUS_MAP,
    KIND_URL,
)

SECRET_MASK = "••••••••"
MAX_VALUE_LENGTH = 20000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SettingsError(Exception):
    """``errors``: {key: message}."""

    def __init__(self, errors):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def _is_empty(value):
    return value is None or value == "" or value == {} or value == []


def _clean_value(field, value):
    """The value to store for ``field`` (secrets are encrypted by the caller). Raises ValueError."""
    kind = field.kind
    if kind == KIND_BOOLEAN:
        if isinstance(value, bool):
            return value
        if value in ("true", "false"):
            return value == "true"
        raise ValueError("Must be true or false.")
    if kind == KIND_NUMBER:
        if isinstance(value, bool):
            raise ValueError("Must be a number.")
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError("Must be a number.")
        if field.min_value is not None and number < field.min_value:
            raise ValueError(f"Must be at least {field.min_value}.")
        if field.max_value is not None and number > field.max_value:
            raise ValueError(f"Must be at most {field.max_value}.")
        return number
    if kind == KIND_STATUS_MAP:
        if not isinstance(value, dict):
            raise ValueError("Must be an object.")
        cleaned = {}
        for key, target in value.items():
            if not isinstance(key, str) or len(key) > 255:
                raise ValueError("Invalid status.")
            if target in (None, ""):
                continue
            if not isinstance(target, str) or len(target) > 64:
                raise ValueError("Invalid state.")
            cleaned[key] = target
        return cleaned
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError("Must be text.")
    value = str(value).strip()
    if len(value) > MAX_VALUE_LENGTH:
        raise ValueError("Too long.")
    if kind == KIND_URL:
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Must be an http(s) URL.")
        return value.rstrip("/")
    if kind == KIND_EMAIL and not EMAIL_RE.match(value):
        raise ValueError("Must be an email address.")
    if kind == KIND_SELECT and field.options and value not in {str(o.value) for o in field.options}:
        raise ValueError("Not one of the choices.")
    return value


def clean_settings(schema, incoming, stored=None, partial=True):
    """The settings to store: ``incoming`` validated against ``schema`` and merged into ``stored``.

    Unknown keys are ignored. With ``partial``, keys missing from ``incoming`` keep their stored value. Secrets:
    :data:`SECRET_MASK` keeps the stored value, "" / None clears it, anything else is encrypted. Required fields
    must end up with a value. Raises :class:`SettingsError`.
    """
    stored = dict(stored or {})
    incoming = incoming if isinstance(incoming, dict) else {}
    result = {}
    errors = {}
    for field in schema:
        key = field.key
        if key not in incoming:
            if partial and key in stored:
                result[key] = stored[key]
            continue
        value = incoming[key]
        if field.kind == KIND_SECRET:
            if value == SECRET_MASK:
                if stored.get(key):
                    result[key] = stored[key]
                continue
            if _is_empty(value):
                continue
            if not isinstance(value, str) or len(value) > MAX_VALUE_LENGTH:
                errors[key] = "Invalid value."
                continue
            result[key] = encrypt_data(value.strip())
            continue
        if _is_empty(value):
            continue
        try:
            result[key] = _clean_value(field, value)
        except ValueError as e:
            errors[key] = str(e)
    for field in schema:
        if field.required and _is_empty(result.get(field.key)) and field.key not in errors:
            errors[field.key] = "Required."
    if errors:
        raise SettingsError(errors)
    return result


def decrypt_settings(schema, stored):
    """The settings a plugin works with: secrets decrypted, defaults filled in."""
    stored = stored or {}
    values = {}
    for field in schema:
        value = stored.get(field.key)
        if field.kind == KIND_SECRET:
            value = decrypt_data(value) if value else ""
        if _is_empty(value) and field.default is not None:
            value = field.default
        values[field.key] = value
    return values


def public_settings(schema, stored):
    """What the browser sees: values (defaults filled in), secrets replaced by the mask, and ``secrets_set``."""
    stored = stored or {}
    values = {}
    secrets_set = []
    for field in schema:
        value = stored.get(field.key)
        if field.kind == KIND_SECRET:
            if value:
                secrets_set.append(field.key)
                values[field.key] = SECRET_MASK
            else:
                values[field.key] = ""
            continue
        values[field.key] = field.default if _is_empty(value) and field.default is not None else value
    return values, secrets_set


def missing_required(schema, stored):
    """Keys of required fields without a value."""
    stored = stored or {}
    return [f.key for f in schema if f.required and _is_empty(stored.get(f.key))]


def resolve_form_settings(schema, incoming, stored):
    """Plain settings for a connection test of unsaved form values: masked secrets take the stored value."""
    merged = dict(stored or {})
    incoming = incoming if isinstance(incoming, dict) else {}
    for field in schema:
        if field.key not in incoming:
            continue
        value = incoming[field.key]
        if field.kind == KIND_SECRET:
            if value == SECRET_MASK:
                continue
            merged[field.key] = encrypt_data(value) if isinstance(value, str) and value else ""
            continue
        if _is_empty(value):
            merged.pop(field.key, None)
            continue
        try:
            merged[field.key] = _clean_value(field, value)
        except ValueError as e:
            raise SettingsError({field.key: str(e)})
    return decrypt_settings(schema, merged)
