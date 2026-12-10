# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Atlassian Document Format → HTML: structure, marks and escaping."""

import pytest

from plane.plugins.jira.adf import adf_to_html

pytestmark = pytest.mark.unit


def d(*content):
    return {"type": "doc", "version": 1, "content": list(content)}


def p(*content):
    return {"type": "paragraph", "content": list(content)}


def t(text, *marks):
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return node


def test_empty_values():
    assert adf_to_html(None) == ""
    assert adf_to_html(42) == ""
    assert adf_to_html({"type": "doc", "content": []}) == ""
    assert adf_to_html("   ") == ""


def test_plain_string_becomes_escaped_paragraphs():
    assert adf_to_html("line 1\nline <2>\n\nnext") == "<p>line 1<br>line &lt;2&gt;</p><p>next</p>"


def test_paragraphs_headings_and_marks():
    html = adf_to_html(
        d(
            {"type": "heading", "attrs": {"level": 2}, "content": [t("Title")]},
            p(
                t("bold", {"type": "strong"}),
                t(" "),
                t("it", {"type": "em"}),
                t("del", {"type": "strike"}),
                t("u", {"type": "underline"}),
                t("x()", {"type": "code"}),
                t("2", {"type": "subsup", "attrs": {"type": "sub"}}),
                t("3", {"type": "subsup", "attrs": {"type": "sup"}}),
                t("red", {"type": "textColor", "attrs": {"color": "#ff0000"}}),
                {"type": "hardBreak"},
                t("site", {"type": "link", "attrs": {"href": "https://example.com/a?b=1&c=2"}}, {"type": "strong"}),
            ),
        )
    )
    assert html == (
        "<h2>Title</h2><p><strong>bold</strong> <em>it</em><s>del</s><u>u</u><code>x()</code><sub>2</sub>"
        "<sup>3</sup>red<br>"
        '<a href="https://example.com/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer nofollow">'
        "<strong>site</strong></a></p>"
    )


def test_heading_level_is_clamped():
    assert adf_to_html(d({"type": "heading", "attrs": {"level": 9}, "content": [t("x")]})) == "<h6>x</h6>"
    assert adf_to_html(d({"type": "heading", "attrs": {"level": "1><script>"}, "content": [t("x")]})) == "<h1>x</h1>"


def test_lists():
    item = {"type": "listItem", "content": [p(t("one"))]}
    bare = {"type": "listItem", "content": [t("bare")]}
    html = adf_to_html(
        d(
            {"type": "bulletList", "content": [item, bare]},
            {"type": "orderedList", "attrs": {"order": 3}, "content": [item]},
            {"type": "orderedList", "attrs": {"order": '1"><script>'}, "content": [item]},
            {
                "type": "taskList",
                "content": [
                    {"type": "taskItem", "attrs": {"state": "DONE"}, "content": [t("done")]},
                    {"type": "taskItem", "attrs": {"state": "TODO"}, "content": [t("todo")]},
                ],
            },
        )
    )
    assert html == (
        "<ul><li><p>one</p></li><li><p>bare</p></li></ul>"
        '<ol start="3"><li><p>one</p></li></ol>'
        "<ol><li><p>one</p></li></ol>"
        "<ul><li><p>☑ done</p></li><li><p>☐ todo</p></li></ul>"
    )


def test_code_blocks_quotes_panels_rules():
    html = adf_to_html(
        d(
            {"type": "codeBlock", "attrs": {"language": "python"}, "content": [t("if a < b:\n    pass")]},
            {"type": "codeBlock", "attrs": {"language": 'x" onclick="alert(1)'}, "content": [t("<b>")]},
            {"type": "blockquote", "content": [p(t("quoted"))]},
            {"type": "panel", "attrs": {"panelType": "warning"}, "content": [p(t("careful"))]},
            {"type": "rule"},
            {"type": "expand", "attrs": {"title": "More <info>"}, "content": [p(t("hidden"))]},
        )
    )
    assert html == (
        '<pre><code class="language-python">if a &lt; b:\n    pass</code></pre>'
        "<pre><code>&lt;b&gt;</code></pre>"
        "<blockquote><p>quoted</p></blockquote>"
        "<blockquote><p>careful</p></blockquote>"
        "<hr>"
        "<p><strong>More &lt;info&gt;</strong></p><p>hidden</p>"
    )


def test_inline_nodes():
    html = adf_to_html(
        d(
            p(
                {"type": "mention", "attrs": {"id": "abc", "text": "@Jane <Doe>"}},
                t(" "),
                {"type": "mention", "attrs": {"id": "abc", "text": "Bob"}},
                t(" "),
                {"type": "emoji", "attrs": {"shortName": ":smile:", "text": "😄"}},
                {"type": "emoji", "attrs": {"shortName": ":custom:"}},
                t(" "),
                {"type": "date", "attrs": {"timestamp": "1767225600000"}},
                t(" "),
                {"type": "status", "attrs": {"text": "in progress", "color": "blue"}},
                t(" "),
                {"type": "inlineCard", "attrs": {"url": "https://acme.atlassian.net/browse/WEB-1"}},
                {"type": "inlineCard", "attrs": {"url": "javascript:alert(1)"}},
            )
        )
    )
    assert html == (
        "<p><strong>@Jane &lt;Doe&gt;</strong> <strong>@Bob</strong> 😄:custom: 2026-01-01 <code>IN PROGRESS</code> "
        '<a href="https://acme.atlassian.net/browse/WEB-1" target="_blank" rel="noopener noreferrer nofollow">'
        "https://acme.atlassian.net/browse/WEB-1</a></p>"
    )


def test_tables():
    html = adf_to_html(
        d(
            {
                "type": "table",
                "content": [
                    {
                        "type": "tableRow",
                        "content": [
                            {"type": "tableHeader", "content": [p(t("Name"))]},
                            {"type": "tableHeader", "attrs": {"colspan": 2}, "content": [p(t("Value"))]},
                        ],
                    },
                    {
                        "type": "tableRow",
                        "content": [
                            {"type": "tableCell", "attrs": {"colspan": '2" onclick="x'}, "content": [p(t("a"))]},
                            {"type": "tableCell", "content": []},
                        ],
                    },
                ],
            }
        )
    )
    assert html == (
        '<table><tbody><tr><th><p>Name</p></th><th colspan="2"><p>Value</p></th></tr>'
        "<tr><td><p>a</p></td><td><p></p></td></tr></tbody></table>"
    )


def test_media_becomes_a_placeholder():
    html = adf_to_html(
        d(
            {
                "type": "mediaSingle",
                "content": [{"type": "media", "attrs": {"id": "f-1", "type": "file", "alt": "shot<1>.png"}}],
            },
            {"type": "mediaGroup", "content": [{"type": "media", "attrs": {"id": "f-2", "type": "file"}}]},
            p({"type": "mediaInline", "attrs": {"id": "f-3", "alt": "spec.pdf"}}),
        )
    )
    assert html == (
        "<p><em>[Attachment: shot&lt;1&gt;.png]</em></p><p><em>[Attachment]</em></p>"
        "<p><em>[Attachment: spec.pdf]</em></p>"
    )


def test_unknown_nodes_keep_their_text():
    html = adf_to_html(
        d(
            {"type": "fancyNewBlock", "content": [p(t("inside"))]},
            p({"type": "mysteryInline", "text": "<odd>"}),
            {"type": "extension", "attrs": {"extensionKey": "x"}},
        )
    )
    assert html == "<p>inside</p><p>&lt;odd&gt;</p>"


@pytest.mark.parametrize(
    "href",
    [
        "javascript:alert(1)",
        " JaVaScRiPt:alert(1)",
        "data:text/html;base64,PHNjcmlwdD4=",
        "vbscript:msgbox",
        "java\nscript:alert(1)",
        "//evil.example.com",
    ],
)
def test_unsafe_links_are_dropped(href):
    html = adf_to_html(d(p(t("click", {"type": "link", "attrs": {"href": href}}))))
    assert html == "<p>click</p>"


def test_everything_is_escaped():
    payload = '<script>alert("x")</script><img src=x onerror=alert(1)>'
    html = adf_to_html(
        d(
            p(t(payload)),
            p(t("a", {"type": "link", "attrs": {"href": 'https://x.com/" onmouseover="alert(1)'}})),
            {"type": "heading", "attrs": {"level": 1}, "content": [t(payload)]},
            {"type": "codeBlock", "content": [t(payload)]},
            p({"type": "mention", "attrs": {"text": payload}}),
            p({"type": "status", "attrs": {"text": payload}}),
            p({"type": "emoji", "attrs": {"text": payload}}),
            {"type": "expand", "attrs": {"title": payload}, "content": []},
            {"type": "mediaSingle", "content": [{"type": "media", "attrs": {"alt": payload}}]},
            {"type": payload, "text": payload},
        )
    )
    assert "<script" not in html and "<img" not in html
    assert 'onmouseover="' not in html
    assert "&quot; onmouseover=&quot;alert(1)" in html
    assert html.count("&lt;script&gt;") >= 8


def test_deep_nesting_does_not_recurse_forever():
    node = p(t("deep"))
    for _ in range(5000):
        node = {"type": "blockquote", "content": [node]}
    html = adf_to_html(d(node))
    assert "deep" in html
