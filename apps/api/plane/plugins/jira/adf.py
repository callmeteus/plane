# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Atlassian Document Format (ADF, the rich text of Jira Cloud descriptions and comments) → safe HTML.

Every text and attribute is escaped; only a fixed set of tags is produced and links keep ``http``, ``https`` and
``mailto`` URLs only, so nothing from Jira can inject markup. Covered: paragraphs, headings, bold / italic / strike /
underline / code / sub / sup / links, bullet / ordered / task / decision lists, code blocks, blockquotes, panels (as
blockquotes), expands, rules, hard breaks, mentions (``@name``), emoji, dates, status lozenges, smart links, tables
and media (a placeholder with the file name, or what the caller's ``media`` hook returns, e.g. an inline image
placeholder; external images become links). Unknown nodes keep their text. A plain string (wiki markup of older
APIs) becomes escaped paragraphs.
"""

# Python imports
import re
from datetime import datetime, timezone
from html import escape

MAX_DEPTH = 64
MAX_NODES = 100000
SAFE_SCHEMES = ("http://", "https://", "mailto:")
LANGUAGE_RE = re.compile(r"^[A-Za-z0-9_+#.-]{1,32}$")

MARK_TAGS = {"strong": "strong", "em": "em", "strike": "s", "underline": "u", "code": "code"}


def _text(value):
    return escape(str(value), quote=False) if value is not None else ""


def _attr(value):
    return escape(str(value), quote=True)


def safe_url(url):
    """``url`` when its scheme is http(s) or mailto, else None."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or any(ord(c) < 32 for c in url):
        return None
    return url if url.lower().startswith(SAFE_SCHEMES) else None


def _link(url, label):
    href = safe_url(url)
    if href is None:
        return label
    return f'<a href="{_attr(href)}" target="_blank" rel="noopener noreferrer nofollow">{label}</a>'


def _apply_marks(html, marks):
    link = None
    for mark in marks or []:
        if not isinstance(mark, dict):
            continue
        kind = mark.get("type")
        attrs = mark.get("attrs") or {}
        if kind in MARK_TAGS:
            tag = MARK_TAGS[kind]
            html = f"<{tag}>{html}</{tag}>"
        elif kind == "subsup":
            tag = "sub" if attrs.get("type") == "sub" else "sup"
            html = f"<{tag}>{html}</{tag}>"
        elif kind == "link":
            link = attrs.get("href")
        # textColor, backgroundColor, alignment, indentation, border...: dropped
    if link is not None:
        html = _link(link, html)
    return html


def _date(timestamp):
    try:
        return datetime.fromtimestamp(int(timestamp) / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def plain_text(node):
    """The text content of a node (used for code blocks, unknown nodes and nodes nested too deep). Iterative, so
    deeply nested documents can't exhaust the stack."""
    parts = []
    stack = [node]
    visited = 0
    while stack and visited < MAX_NODES:
        current = stack.pop()
        visited += 1
        if isinstance(current, str):
            parts.append(current)
        elif isinstance(current, list):
            stack.extend(reversed(current))
        elif isinstance(current, dict):
            kind = current.get("type")
            attrs = current.get("attrs") if isinstance(current.get("attrs"), dict) else {}
            if kind == "text":
                parts.append(str(current.get("text") or ""))
            elif kind == "hardBreak":
                parts.append("\n")
            elif kind in ("mention", "emoji", "status"):
                parts.append(str(attrs.get("text") or attrs.get("shortName") or ""))
            elif isinstance(current.get("content"), list):
                stack.append(current["content"])
    return "".join(parts)


def media_nodes(value):
    """The ``media`` / ``mediaInline`` nodes of a document that point to a file (``attrs.type`` "file"), in document
    order (the order Jira renders them in ``renderedFields``). Iterative, like :func:`plain_text`."""
    found = []
    stack = [value]
    visited = 0
    while stack and visited < MAX_NODES:
        current = stack.pop()
        visited += 1
        if isinstance(current, list):
            stack.extend(reversed(current))
        elif isinstance(current, dict):
            attrs = current.get("attrs") if isinstance(current.get("attrs"), dict) else {}
            if current.get("type") in ("media", "mediaInline") and attrs.get("type", "file") == "file":
                found.append(current)
            elif isinstance(current.get("content"), list):
                stack.append(current["content"])
    return found


class _Converter:
    def __init__(self, media=None):
        # media(node) -> HTML of a media node, or None for the default placeholder
        self.media = media

    def children(self, node, depth):
        content = node.get("content") if isinstance(node, dict) else None
        if not isinstance(content, list):
            return ""
        return "".join(self.node(child, depth + 1) for child in content)

    def block(self, node, depth):
        """Content of a container that must hold blocks (list items, cells, quotes): inline content is wrapped."""
        html = self.children(node, depth)
        content = node.get("content") or []
        if content and all(isinstance(c, dict) and c.get("type") in INLINE_TYPES for c in content):
            return f"<p>{html}</p>"
        return html or "<p></p>"

    def node(self, node, depth=0):
        if depth > MAX_DEPTH:
            return _text(plain_text(node))
        if isinstance(node, str):
            return _text(node)
        if not isinstance(node, dict):
            return ""
        kind = node.get("type")
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        handler = getattr(self, f"n_{kind}", None) if isinstance(kind, str) and kind.isidentifier() else None
        if handler is not None:
            return handler(node, attrs, depth)
        # unknown node: keep its content (blocks) or its text
        content = node.get("content")
        if isinstance(content, list) and content:
            return self.children(node, depth)
        text = node.get("text") or attrs.get("text")
        return _text(text) if text else ""

    # -- document and blocks -------------------------------------------------------------------------------------

    def n_doc(self, node, attrs, depth):
        return self.children(node, depth)

    def n_paragraph(self, node, attrs, depth):
        return f"<p>{self.children(node, depth)}</p>"

    def n_heading(self, node, attrs, depth):
        try:
            level = min(max(int(attrs.get("level") or 1), 1), 6)
        except (TypeError, ValueError):
            level = 1
        return f"<h{level}>{self.children(node, depth)}</h{level}>"

    def n_bulletList(self, node, attrs, depth):
        return f"<ul>{self.children(node, depth)}</ul>"

    def n_orderedList(self, node, attrs, depth):
        start = attrs.get("order")
        try:
            start = int(start) if start is not None else 1
        except (TypeError, ValueError):
            start = 1
        opening = f'<ol start="{start}">' if start != 1 and start >= 0 else "<ol>"
        return f"{opening}{self.children(node, depth)}</ol>"

    def n_listItem(self, node, attrs, depth):
        return f"<li>{self.block(node, depth)}</li>"

    def n_taskList(self, node, attrs, depth):
        return f"<ul>{self.children(node, depth)}</ul>"

    def n_taskItem(self, node, attrs, depth):
        box = "☑" if str(attrs.get("state") or "").upper() == "DONE" else "☐"
        return f"<li><p>{box} {self.children(node, depth)}</p></li>"

    def n_decisionList(self, node, attrs, depth):
        return f"<ul>{self.children(node, depth)}</ul>"

    def n_decisionItem(self, node, attrs, depth):
        return f"<li><p>◆ {self.children(node, depth)}</p></li>"

    def n_codeBlock(self, node, attrs, depth):
        code = _text(plain_text(node.get("content") or []))
        language = attrs.get("language")
        if isinstance(language, str) and LANGUAGE_RE.match(language):
            return f'<pre><code class="language-{_attr(language)}">{code}</code></pre>'
        return f"<pre><code>{code}</code></pre>"

    def n_blockquote(self, node, attrs, depth):
        return f"<blockquote>{self.block(node, depth)}</blockquote>"

    def n_panel(self, node, attrs, depth):
        return f"<blockquote>{self.block(node, depth)}</blockquote>"

    def n_expand(self, node, attrs, depth):
        title = attrs.get("title")
        heading = f"<p><strong>{_text(title)}</strong></p>" if title else ""
        return f"{heading}{self.children(node, depth)}"

    n_nestedExpand = n_expand

    def n_rule(self, node, attrs, depth):
        return "<hr>"

    def n_layoutSection(self, node, attrs, depth):
        return self.children(node, depth)

    def n_layoutColumn(self, node, attrs, depth):
        return self.children(node, depth)

    def n_bodiedExtension(self, node, attrs, depth):
        return self.children(node, depth)

    def n_extension(self, node, attrs, depth):
        return ""

    def n_placeholder(self, node, attrs, depth):
        return ""

    # -- tables --------------------------------------------------------------------------------------------------

    def n_table(self, node, attrs, depth):
        return f"<table><tbody>{self.children(node, depth)}</tbody></table>"

    def n_tableRow(self, node, attrs, depth):
        return f"<tr>{self.children(node, depth)}</tr>"

    def _cell(self, tag, node, attrs, depth):
        spans = ""
        for key in ("colspan", "rowspan"):
            try:
                value = int(attrs.get(key) or 1)
            except (TypeError, ValueError):
                value = 1
            if 1 < value <= 100:
                spans += f' {key}="{value}"'
        return f"<{tag}{spans}>{self.block(node, depth)}</{tag}>"

    def n_tableHeader(self, node, attrs, depth):
        return self._cell("th", node, attrs, depth)

    def n_tableCell(self, node, attrs, depth):
        return self._cell("td", node, attrs, depth)

    # -- media ---------------------------------------------------------------------------------------------------

    def _media_name(self, attrs):
        return str(attrs.get("alt") or attrs.get("filename") or attrs.get("__fileName") or "").strip()

    def n_media(self, node, attrs, depth):
        if attrs.get("type") in ("link", "external") and safe_url(attrs.get("url")):
            return f"<p>{_link(attrs.get('url'), _text(attrs.get('url')))}</p>"
        if self.media is not None:
            html = self.media(node)
            if html is not None:
                return html
        name = self._media_name(attrs)
        label = f"Attachment: {name}" if name else "Attachment"
        return f"<p><em>[{_text(label)}]</em></p>"

    def n_mediaSingle(self, node, attrs, depth):
        return self.children(node, depth)

    def n_mediaGroup(self, node, attrs, depth):
        return self.children(node, depth)

    def n_mediaInline(self, node, attrs, depth):
        name = self._media_name(attrs)
        return f"<em>[{_text(f'Attachment: {name}' if name else 'Attachment')}]</em>"

    def n_caption(self, node, attrs, depth):
        inner = self.children(node, depth)
        return f"<p><em>{inner}</em></p>" if inner else ""

    # -- inline --------------------------------------------------------------------------------------------------

    def n_text(self, node, attrs, depth):
        return _apply_marks(_text(node.get("text") or ""), node.get("marks"))

    def n_hardBreak(self, node, attrs, depth):
        return "<br>"

    def n_mention(self, node, attrs, depth):
        name = str(attrs.get("text") or "").strip() or "someone"
        if not name.startswith("@"):
            name = f"@{name}"
        return f"<strong>{_text(name)}</strong>"

    def n_emoji(self, node, attrs, depth):
        return _text(attrs.get("text") or attrs.get("shortName") or "")

    def n_date(self, node, attrs, depth):
        return _text(_date(attrs.get("timestamp")))

    def n_status(self, node, attrs, depth):
        text = str(attrs.get("text") or "").strip()
        return f"<code>{_text(text.upper())}</code>" if text else ""

    def n_inlineCard(self, node, attrs, depth):
        url = attrs.get("url")
        if safe_url(url):
            return _link(url, _text(url))
        return ""

    def n_blockCard(self, node, attrs, depth):
        inline = self.n_inlineCard(node, attrs, depth)
        return f"<p>{inline}</p>" if inline else ""

    n_embedCard = n_blockCard


INLINE_TYPES = {
    "text",
    "hardBreak",
    "mention",
    "emoji",
    "date",
    "status",
    "inlineCard",
    "mediaInline",
    "placeholder",
}

_CONVERTER = _Converter()


def adf_to_html(value, media=None):
    """HTML of an ADF document (dict), of a plain string (escaped paragraphs), or "" for anything else.

    ``media``: called with each block ``media`` node pointing to a file; returns its HTML (a block, e.g. an inline
    image placeholder) or None for the "[Attachment: name]" line. Its output is trusted (not escaped)."""
    if value is None:
        return ""
    if isinstance(value, str):
        text = value.replace("\r\n", "\n").strip()
        if not text:
            return ""
        paragraphs = [p for p in re.split(r"\n{2,}", text) if p.strip()]
        return "".join(f"<p>{'<br>'.join(_text(line) for line in p.split(chr(10)))}</p>" for p in paragraphs)
    if not isinstance(value, dict):
        return ""
    return (_Converter(media) if media is not None else _CONVERTER).node(value)
