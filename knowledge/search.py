"""kiwix-serve's search and article pages, as `ask` uses them.

`GET /search?pattern=...&format=xml&books.filter.lang=deu` answers the
hits of one language. Kiwix-serve refuses a search over books of two
languages (HTTP 400). Each search therefore names one. A language with no book
answers 400 too, and that reads as no hits. `/content/<book>/<path>` is
an article. Standard library only.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

PAGE_LENGTH = 8

# Pages that list or classify, never answer: category, file and list pages of
# the wikis, tag and ranking pages of the Q&A sites.
_NOT_ARTICLES = re.compile(r"^(Kategorie|Category|Datei|File|Liste|List of|Zutat|_categories|Highest Voted|Newest)\b",
                           re.IGNORECASE)


@dataclass(frozen=True)
class Hit:
    """One article found: its title, its path (`/content/<book>/...`) and its collection's title."""

    title: str
    link: str
    book: str


def search(base_url: str, pattern: str, language: str, *, timeout: float = 30.0) -> list[Hit]:
    """The articles that match `pattern` in the books of `language` (`deu`, `eng`).

    Raises OSError when kiwix-serve cannot be reached. A refused search
    (HTTP 400, no book in that language) is an empty answer.
    """
    query = urllib.parse.urlencode({"pattern": pattern, "format": "xml", "pageLength": PAGE_LENGTH,
                                    "books.filter.lang": language})
    try:
        with urllib.request.urlopen(f"{base_url}/search?{query}", timeout=timeout) as response:
            root = ET.fromstring(response.read())
    except urllib.error.HTTPError as error:
        if error.code == 400:
            return []
        raise
    except ET.ParseError:
        return []
    hits = []
    for item in root.iter("item"):
        title, link = (item.findtext("title") or "").strip(), (item.findtext("link") or "").strip()
        if link and not _NOT_ARTICLES.match(title) and "questions/tagged" not in link:
            hits.append(Hit(title, link, (item.findtext("book/title") or "").strip()))
    return hits


def top_hits(lists: list[list[Hit]], keep: int) -> list[Hit]:
    """`keep` hits from several searches, each search's best first, no article twice.

    The merge is round robin. One search's tenth hit is worth less than
    another's first. A German and an English search must both be heard.
    """
    seen, merged = set(), []
    for rank in range(max((len(hits) for hits in lists), default=0)):
        for hits in lists:
            if rank < len(hits) and hits[rank].link not in seen:
                seen.add(hits[rank].link)
                merged.append(hits[rank])
    return merged[:keep]


def article(base_url: str, link: str, *, timeout: float = 30.0) -> str:
    """The HTML of the article at `link`, or "" when it cannot be read."""
    try:
        with urllib.request.urlopen(f"{base_url}{urllib.parse.quote(link, safe='/%:@')}", timeout=timeout) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return ""
