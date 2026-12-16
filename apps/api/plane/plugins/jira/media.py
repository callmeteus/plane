# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Which attachment of a Jira issue an ADF ``media`` node shows (images pasted in descriptions and comments).

An ADF media node (``{"type": "media", "attrs": {"type": "file", "id": "<uuid>", "collection": "", "alt": ...}}``)
points to a file of Atlassian's Media Services by its media file id, a UUID. The REST attachment of the issue
(``fields.attachment[]``: ``id``, ``filename``, ``mimeType``, ``size``, ``content``) has a numeric id, and the REST
API has no call that maps one to the other (the attachment JSON does not carry the media id). Two things do connect
them:

1. ``expand=renderedFields`` (bulkfetch ``"expand": ["renderedFields"]``; ``expand=renderedBody`` on the comment
   API) returns the description and comment bodies rendered to HTML, where every file node is an ``<img>`` / ``<a>``
   whose URL holds the REST attachment id (``/rest/api/3/attachment/content/<id>``,
   ``/rest/api/3/attachment/thumbnail/<id>``, or ``/secure/attachment/<id>/<name>`` /
   ``/secure/thumbnail/<id>/<name>`` depending on the site), in document order;
2. ``attrs.alt`` of an image node is, unless someone edited the alt text, the file name of the attachment.

:func:`map_media` uses both: the rendered order when it lists as many attachments as the document has file nodes (an
exact, position by position mapping), checked against the file name; else the file name when it is unique on the
issue; else the newest attachment with that name. A node that can't be mapped keeps the "[Attachment: name]" text.
"""

# Python imports
import re
from html import unescape

URL_ATTR_RE = re.compile(r"""\b(?:src|href)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.IGNORECASE)
ATTACHMENT_URL_RES = (
    re.compile(r"/rest/api/(?:2|3|latest)/attachment/(?:content|thumbnail)/(\d+)(?:[/?#]|$)"),
    re.compile(r"/secure/(?:attachment|thumbnail)/(\d+)(?:[/?#]|$)"),
)
MAX_RENDERED_LENGTH = 2_000_000


def rendered_attachment_ids(html):
    """The attachment ids the rendered HTML links to, in order; the same id twice in a row (an image wrapped in a
    link to itself, a thumbnail and its file) counts once. None when there is no rendered HTML."""
    if not isinstance(html, str):
        return None
    ids = []
    for match in URL_ATTR_RE.finditer(html[:MAX_RENDERED_LENGTH]):
        url = unescape(match.group(1) if match.group(1) is not None else match.group(2))
        for pattern in ATTACHMENT_URL_RES:
            found = pattern.search(url)
            if found:
                if not ids or ids[-1] != found.group(1):
                    ids.append(found.group(1))
                break
    return ids


def media_name(attrs):
    return str(attrs.get("alt") or attrs.get("filename") or attrs.get("__fileName") or "").strip()


def map_media(nodes, rendered_ids, attachments):
    """``{id(node): attachment id}`` for the media ``nodes`` (document order) of a description or comment.

    ``rendered_ids``: :func:`rendered_attachment_ids` of its rendered HTML (or None). ``attachments``: ``{attachment
    id: file name}`` of the issue."""
    by_name = {}
    for attachment_id, filename in attachments.items():
        by_name.setdefault(str(filename or "").strip(), []).append(attachment_id)
    positional = rendered_ids if rendered_ids is not None and len(rendered_ids) == len(nodes) else None
    mapping = {}
    for index, node in enumerate(nodes):
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        name = media_name(attrs)
        named = by_name.get(name, []) if name else []
        position = positional[index] if positional and positional[index] in attachments else None
        if position and (not named or position in named):
            chosen = position
        elif len(named) == 1:
            chosen = named[0]
        elif position:
            # the alt text was edited: the rendered order still says which file it is
            chosen = position
        elif named:
            # the same name twice (e.g. two "image.png"): the newest
            chosen = max(named, key=lambda i: (len(i), i))
        else:
            chosen = None
        if chosen is not None:
            mapping[id(node)] = chosen
    return mapping
