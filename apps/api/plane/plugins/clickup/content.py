# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""ClickUp text → safe HTML.

- :func:`markdown_to_html`: a task's ``markdown_description``. A small converter for the Markdown ClickUp writes
  (headings, paragraphs, line breaks, bullet / numbered / check lists, quotes, fenced code, tables, rules, bold,
  italic, strike, inline code, links). Raw HTML in the source is **escaped**, never passed through, and links only
  keep ``http(s)``/``mailto`` URLs. Images become links (they live on ClickUp's servers).
- :func:`comment_to_html`: a comment's rich ``comment`` array (Quill-like segments: ``text`` + ``attributes``;
  block attributes such as lists sit on the ``"\\n"`` segment that ends the line), else its ``comment_text``.
- :func:`text_to_html`: plain text (``text_content``) with paragraphs and line breaks.

Everything goes through :func:`sanitize` (nh3 with a small allowlist) at the end, as a second line of defence.
"""

# Python imports
import re
from html import escape

# Third party imports
import nh3

ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "em",
    "s",
    "u",
    "code",
    "pre",
    "a",
    "ul",
    "ol",
    "li",
    "blockquote",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}
ALLOWED_ATTRIBUTES = {"a": {"href"}}
URL_SCHEMES = {"http", "https", "mailto"}
SAFE_URL_RE = re.compile(r"^(https?://|mailto:)", re.IGNORECASE)


def sanitize(html):
    """``html`` restricted to :data:`ALLOWED_TAGS` (links: http(s)/mailto, ``rel="noopener noreferrer nofollow"``)."""
    return nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
    )


def _link(url, label):
    """An anchor for an already HTML-escaped ``url`` / ``label``; just the label when the URL is not safe."""
    url = url.strip()
    if not SAFE_URL_RE.match(url):
        return label
    return f'<a href="{url}">{label or url}</a>'


# ------------------------------------------------------------------------------------------------------------------
# Markdown
# ------------------------------------------------------------------------------------------------------------------

_PLACEHOLDER = "\x00{}\x00"
_PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")
_CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1")
# a URL may hold one level of balanced parentheses (e.g. Wikipedia links)
_URL = r"((?:[^()\s]|\([^()\s]*\))+)"
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(\s*" + _URL + r"(?:\s+&quot;[^)]*&quot;)?\s*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(\s*" + _URL + r"(?:\s+&quot;[^)]*&quot;)?\s*\)")
_AUTOLINK_RE = re.compile(r"&lt;((?:https?://|mailto:)[^\s&]+(?:&amp;[^\s&]+)*)&gt;", re.IGNORECASE)
_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__")
_ITALIC_RE = re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])|(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])")
_STRIKE_RE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~")
_ESCAPED_CHAR_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|~>])")

_FENCE_RE = re.compile(r"^\s{0,3}(```+|~~~+)\s*([\w+-]*)\s*$")
_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s{0,3}((\*\s*){3,}|(-\s*){3,}|(_\s*){3,})$")
_QUOTE_RE = re.compile(r"^\s{0,3}>\s?(.*)$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")


def _inline(text):
    """Inline Markdown of one line/paragraph → HTML (the text is escaped first)."""
    stash = []

    def keep(html):
        stash.append(html)
        return _PLACEHOLDER.format(len(stash) - 1)

    # backslash escapes and code spans are taken out before anything else
    text = _ESCAPED_CHAR_RE.sub(lambda m: keep(escape(m.group(1))), text)
    text = _CODE_SPAN_RE.sub(lambda m: keep(f"<code>{escape(m.group(2).strip())}</code>"), text)
    text = escape(text, quote=True)
    text = _IMAGE_RE.sub(lambda m: keep(_link(m.group(2), m.group(1) or m.group(2))), text)
    text = _LINK_RE.sub(lambda m: keep(_link(m.group(2), _emphasis(m.group(1)))), text)
    text = _AUTOLINK_RE.sub(lambda m: keep(_link(m.group(1), m.group(1))), text)
    text = _emphasis(text)
    # placeholders can nest (a link label with code): restore until none is left
    for _ in range(3):
        if "\x00" not in text:
            break
        text = _PLACEHOLDER_RE.sub(lambda m: stash[int(m.group(1))], text)
    return text


def _emphasis(text):
    text = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
    text = _ITALIC_RE.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)
    return _STRIKE_RE.sub(lambda m: f"<s>{m.group(1)}</s>", text)


def _table_cells(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]


def _list_html(items):
    """``items``: (indent, ordered, html) → nested ``<ul>``/``<ol>``."""
    out = []
    stack = []  # (indent, tag)
    for indent, ordered, html in items:
        tag = "ol" if ordered else "ul"
        while stack and indent < stack[-1][0]:
            out.append(f"</li></{stack.pop()[1]}>")
        if stack and indent == stack[-1][0] and tag != stack[-1][1]:
            out.append(f"</li></{stack.pop()[1]}>")
        if not stack or indent > stack[-1][0]:
            out.append(f"<{tag}>")
            stack.append((indent, tag))
        else:
            out.append("</li>")
        out.append(f"<li>{html}")
    while stack:
        out.append(f"</li></{stack.pop()[1]}>")
    return "".join(out)


def _blocks(lines):
    out = []
    paragraph = []
    i = 0

    def flush():
        if paragraph:
            out.append(f"<p>{'<br>'.join(_inline(line.strip()) for line in paragraph)}</p>")
            paragraph.clear()

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            flush()
            i += 1
            continue
        fence = _FENCE_RE.match(line)
        if fence:
            flush()
            marker = fence.group(1)
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(marker):
                code.append(lines[i])
                i += 1
            i += 1  # the closing fence (or the end)
            out.append(f"<pre><code>{escape(chr(10).join(code))}</code></pre>")
            continue
        heading = _HEADING_RE.match(line)
        if heading:
            flush()
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            i += 1
            continue
        if _HR_RE.match(line):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if _QUOTE_RE.match(line):
            flush()
            quoted = []
            while i < len(lines) and _QUOTE_RE.match(lines[i]):
                quoted.append(_QUOTE_RE.match(lines[i]).group(1))
                i += 1
            out.append(f"<blockquote>{_blocks(quoted)}</blockquote>")
            continue
        if _LIST_RE.match(line):
            flush()
            items = []
            while i < len(lines):
                match = _LIST_RE.match(lines[i])
                if match:
                    indent = len(match.group(1).expandtabs(4))
                    content = match.group(3)
                    task = _TASK_RE.match(content)
                    if task:
                        box = "☑" if task.group(1).lower() == "x" else "☐"
                        html = f"{box} {_inline(task.group(2))}"
                    else:
                        html = _inline(content)
                    items.append([indent, match.group(2)[0].isdigit(), html])
                    i += 1
                elif lines[i].strip() and lines[i][:1].isspace() and items:
                    # a continuation line of the previous item
                    items[-1][2] += f"<br>{_inline(lines[i].strip())}"
                    i += 1
                else:
                    break
            out.append(_list_html(items))
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEPARATOR_RE.match(lines[i + 1]) and "-" in lines[i + 1]:
            flush()
            header = _table_cells(line)
            rows = []
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                rows.append(_table_cells(lines[i]))
                i += 1
            head = "".join(f"<th>{_inline(cell)}</th>" for cell in header)
            body = "".join("<tr>" + "".join(f"<td>{_inline(cell)}</td>" for cell in row) + "</tr>" for row in rows)
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
            continue
        paragraph.append(line)
        i += 1
    flush()
    return "".join(out)


def markdown_to_html(markdown):
    """Safe HTML of ClickUp Markdown ("" for empty input)."""
    if not markdown or not str(markdown).strip():
        return ""
    lines = str(markdown).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return sanitize(_blocks(lines))


def text_to_html(text):
    """Plain text → paragraphs (blank lines) with ``<br>`` line breaks, escaped."""
    if not text or not str(text).strip():
        return ""
    text = str(text).replace("\r\n", "\n").replace("\r", "\n").strip()
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    return sanitize("".join(f"<p>{'<br>'.join(escape(line) for line in p.split(chr(10)))}</p>" for p in paragraphs))


# ------------------------------------------------------------------------------------------------------------------
# Comments
# ------------------------------------------------------------------------------------------------------------------


def _segment_html(segment):
    """Inline HTML of one comment segment (newlines kept, handled by the caller)."""
    kind = segment.get("type")
    attributes = segment.get("attributes") or {}
    text = segment.get("text")
    if kind == "tag" and not text:
        user = segment.get("user") or {}
        text = f"@{user.get('username') or user.get('email') or ''}"
    if kind == "emoticon" and not text:
        text = (segment.get("emoticon") or {}).get("code") or ""
    if kind == "attachment" and not text:
        attachment = segment.get("attachment") or {}
        text = attachment.get("title") or attachment.get("name") or "attachment"
        attributes = {**attributes, "link": attachment.get("url") or attributes.get("link")}
    if not isinstance(text, str):
        text = ""
    html = escape(text, quote=True)
    if not html.strip("\n"):
        return html
    if attributes.get("code"):
        html = f"<code>{html}</code>"
    if attributes.get("bold"):
        html = f"<strong>{html}</strong>"
    if attributes.get("italic"):
        html = f"<em>{html}</em>"
    if attributes.get("strike"):
        html = f"<s>{html}</s>"
    if attributes.get("underline"):
        html = f"<u>{html}</u>"
    link = attributes.get("link")
    if isinstance(link, str) and link:
        html = _link(escape(link, quote=True), html)
    return html


def _block_kind(attributes):
    attributes = attributes or {}
    listing = attributes.get("list")
    if isinstance(listing, dict):
        listing = listing.get("list")
    if listing in ("bullet", "ordered", "checked", "unchecked"):
        return ("list", listing)
    if attributes.get("code-block"):
        return ("code", None)
    if attributes.get("blockquote"):
        return ("quote", None)
    header = attributes.get("header")
    if isinstance(header, int) and 1 <= header <= 6:
        return ("heading", header)
    return ("p", None)


def _comment_lines(segments):
    """(inline html, block kind) per line of a segment list."""
    lines = []
    current = []
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        html = _segment_html(segment)
        parts = html.split("\n")
        for index, part in enumerate(parts):
            if part:
                current.append(part)
            if index < len(parts) - 1:
                # the block attributes are on the segment holding the newline
                lines.append(("".join(current), _block_kind(segment.get("attributes"))))
                current = []
    if current:
        lines.append(("".join(current), ("p", None)))
    return lines


def comment_to_html(comment):
    """Safe HTML of a ClickUp comment (``comment`` segments, else ``comment_text``)."""
    segments = comment.get("comment")
    if not isinstance(segments, list) or not segments:
        return text_to_html(comment.get("comment_text") or "")
    out = []
    lines = _comment_lines(segments)
    i = 0
    while i < len(lines):
        html, (kind, detail) = lines[i]
        if kind == "list":
            tag = "ol" if detail == "ordered" else "ul"
            items = []
            while i < len(lines) and lines[i][1][0] == "list" and (lines[i][1][1] == "ordered") == (tag == "ol"):
                item_html, (_, item_kind) = lines[i]
                box = {"checked": "☑ ", "unchecked": "☐ "}.get(item_kind, "")
                items.append(f"<li>{box}{item_html}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        if kind == "code":
            code = []
            while i < len(lines) and lines[i][1][0] == "code":
                code.append(lines[i][0])
                i += 1
            out.append(f"<pre><code>{chr(10).join(code)}</code></pre>")
            continue
        if kind == "quote":
            quoted = []
            while i < len(lines) and lines[i][1][0] == "quote":
                quoted.append(lines[i][0])
                i += 1
            out.append(f"<blockquote><p>{'<br>'.join(quoted)}</p></blockquote>")
            continue
        if kind == "heading":
            out.append(f"<h{detail}>{html}</h{detail}>")
        elif html.strip():
            out.append(f"<p>{html}</p>")
        i += 1
    result = sanitize("".join(out))
    return result or text_to_html(comment.get("comment_text") or "")
