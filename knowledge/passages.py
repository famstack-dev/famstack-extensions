"""The text of one article that goes into the prompt: its lead and the paragraphs that name the search terms.

A whole Wikipedia article would fill the prompt. The lead says what the
article is about. The paragraphs that hold a search term are where the
answer to this question is. Articles are the pages kiwix-serve serves,
made by mwoffliner: the text is in `id="mw-content-text"`. Footnotes,
tables and scripts are not text for an answer. Pure code on a string.
"""

from __future__ import annotations

import html
import re

LEAD_CHARS = 1200
TOTAL_CHARS = 3000

_END = re.compile(r'id="catlinks"|class="zim-footer"|id="(?:Einzelnachweise|Literatur|Weblinks|References)"')
_NOT_TEXT = re.compile(r"(?is)<(script|style|table|sup)[^>]*>.*?</\1>")
_BLOCKS = re.compile(r"(?i)</?(?:p|li|h[2-4])[^>]*>")
_TAGS = re.compile(r"<[^>]+>")


def passages(page: str, terms: list[str], *, lead: int = LEAD_CHARS, total: int = TOTAL_CHARS) -> str:
    """The text of `page` to show the model, at most `total` characters.

    The text has the first paragraphs, up to `lead` characters. Then come the
    other paragraphs that contain one of `terms` (lowercase). The ones with
    the most mentions come first.
    """
    start = page.find('id="mw-content-text"')
    body = _END.split(page[start:] if start >= 0 else page)[0]
    body = _NOT_TEXT.sub(" ", body)
    paragraphs = [" ".join(html.unescape(_TAGS.sub(" ", block)).split()) for block in _BLOCKS.split(body)]
    paragraphs = [p for p in paragraphs if len(p) > 25]

    chosen, length = [], 0
    for paragraph in paragraphs:
        if length >= lead:
            break
        chosen.append(paragraph)
        length += len(paragraph)
    rest = sorted(paragraphs[len(chosen):], key=lambda p: -sum(p.lower().count(t) for t in terms))
    for paragraph in rest:
        if length >= total or not any(t in paragraph.lower() for t in terms):
            break
        chosen.append(paragraph)
        length += len(paragraph)
    return "\n".join(chosen)[:total]
