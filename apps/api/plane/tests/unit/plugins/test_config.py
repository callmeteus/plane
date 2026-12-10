# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Plugin settings: validation, secret encryption and masking."""

import pytest

from plane.license.utils.encryption import decrypt_data
from plane.plugins.base import Option, SettingField
from plane.plugins.config import (
    SECRET_MASK,
    SettingsError,
    clean_settings,
    decrypt_settings,
    missing_required,
    public_settings,
    resolve_form_settings,
)

pytestmark = pytest.mark.unit

SCHEMA = [
    SettingField("base_url", "url", "URL", required=True),
    SettingField("api_token", "secret", "Token", required=True),
    SettingField("email", "email", "Email"),
    SettingField("mode", "select", "Mode", options=(Option("a", "A"), Option("b", "B")), default="a"),
    SettingField("verbose", "boolean", "Verbose"),
    SettingField("interval", "number", "Interval", min_value=5, max_value=60),
    SettingField("status_map", "status_map", "Statuses"),
]


def test_secrets_are_encrypted_and_never_returned():
    stored = clean_settings(SCHEMA, {"base_url": "https://jira.example.com/", "api_token": "s3cret"})
    assert stored["base_url"] == "https://jira.example.com"
    assert stored["api_token"] != "s3cret"
    assert decrypt_data(stored["api_token"]) == "s3cret"

    values, secrets_set = public_settings(SCHEMA, stored)
    assert values["api_token"] == SECRET_MASK
    assert secrets_set == ["api_token"]
    assert "s3cret" not in str(values)
    assert values["mode"] == "a"  # default

    assert decrypt_settings(SCHEMA, stored)["api_token"] == "s3cret"


def test_masked_secret_keeps_the_stored_value_and_empty_clears_it():
    stored = clean_settings(SCHEMA, {"base_url": "https://a.io", "api_token": "one"})
    kept = clean_settings(SCHEMA, {"api_token": SECRET_MASK, "email": "me@a.io"}, stored)
    assert decrypt_data(kept["api_token"]) == "one"
    assert kept["base_url"] == "https://a.io"
    changed = clean_settings(SCHEMA, {"api_token": "two"}, kept)
    assert decrypt_data(changed["api_token"]) == "two"
    with pytest.raises(SettingsError) as error:
        clean_settings(SCHEMA, {"api_token": ""}, kept)
    assert error.value.errors == {"api_token": "Required."}


def test_validation_errors_per_field():
    with pytest.raises(SettingsError) as error:
        clean_settings(
            SCHEMA,
            {
                "base_url": "ftp://x",
                "api_token": "t",
                "email": "nope",
                "mode": "z",
                "verbose": "maybe",
                "interval": 2,
                "status_map": ["x"],
            },
        )
    assert set(error.value.errors) == {"base_url", "email", "mode", "verbose", "interval", "status_map"}


def test_unknown_keys_are_ignored_and_types_cleaned():
    stored = clean_settings(
        SCHEMA,
        {
            "base_url": "http://a.io",
            "api_token": "t",
            "verbose": "true",
            "interval": "10",
            "status_map": {"1": "state", "2": ""},
            "evil": "x",
        },
    )
    assert stored["verbose"] is True and stored["interval"] == 10
    assert stored["status_map"] == {"1": "state"}
    assert "evil" not in stored


def test_missing_required_and_form_resolution():
    assert missing_required(SCHEMA, {}) == ["base_url", "api_token"]
    stored = clean_settings(SCHEMA, {"base_url": "https://a.io", "api_token": "saved"})
    values = resolve_form_settings(SCHEMA, {"api_token": SECRET_MASK, "base_url": "https://b.io"}, stored)
    assert values["api_token"] == "saved" and values["base_url"] == "https://b.io"
    values = resolve_form_settings(SCHEMA, {"api_token": "typed"}, stored)
    assert values["api_token"] == "typed"
