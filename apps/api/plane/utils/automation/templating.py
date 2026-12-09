# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Smart values: ``{{work_item.key}}`` placeholders in comment / title / message templates.

Plain string substitution only: a placeholder is replaced by the value of a known key, unknown placeholders are
left as they are, nothing is evaluated. Values are inserted as text; callers that produce HTML escape the result
(``to_html``).
"""

# Python imports
import html
import re

PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-z_]+(?:\.[a-z_]+)?)\s*\}\}")
MAX_RENDERED_LENGTH = 20000


def render(template, values):
    """Replace ``{{key}}`` with ``values[key]`` (stringified); unknown keys stay as typed."""
    if not template:
        return ""

    def replace(match):
        key = match.group(1)
        if key not in values:
            return match.group(0)
        value = values[key]
        return "" if value is None else str(value)

    return PLACEHOLDER_RE.sub(replace, str(template))[:MAX_RENDERED_LENGTH]


def to_html(text):
    """Escaped text as HTML paragraphs (one per line; blank lines kept as empty paragraphs)."""
    lines = (text or "").splitlines() or [""]
    return "".join(f"<p>{html.escape(line)}</p>" if line.strip() else "<p></p>" for line in lines)
