"""kiwix-serve's catalog, search and article pages, as `ask` uses them.

`GET /catalog/v2/entries` lists the books the server holds: each with its
name and flavour, its language and its path `/content/<book>`.

`GET /search?pattern=...&format=xml&books.name=<book>` answers the hits of
one book. `books.filter.lang=deu` instead answers the hits of all books of
one language.

Kiwix-serve refuses a search over books of two languages
(HTTP 400). A language with no book answers 400 too. Both read as no hits. `/content/<book>/<path>` is an article. Standard library only.

Kiwix-serve ranks by full text. That puts "Radio Regenbogen" and the
disambiguation page before the article "Regenbogen", and a dictionary entry
before the encyclopedia article. `search` therefore takes 25 hits, drops the
pages that never answer and puts the article named like the search first.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

PAGE_LENGTH = 25

# Pages that list or classify, never answer: the category, file and list pages
# of the wikis. Kochwiki also has internal "_categories_..." pages. The Q&A
# sites have tag and ranking pages.
_NOT_ARTICLES = re.compile(
    r"^(_categories|(Kategorie|Category|Datei|File|Liste|List of|Zutat|Highest Voted|Newest)\b)", re.IGNORECASE)
_DISAMBIGUATION = re.compile(r"\((Begriffsklärung|disambiguation)\)", re.IGNORECASE)
_LATIN = re.compile(r"[A-Za-zÀ-ÿ]")
_ATOM = "{http://www.w3.org/2005/Atom}"


@dataclass(frozen=True)
class Hit:
    """One article found: its title, its path (`/content/<book>/...`) and its collection's title."""

    title: str
    link: str
    book: str


@dataclass(frozen=True)
class Book:
    """One book the server holds.

    `kiwix` is its name with its flavour (`kochwiki.org_de_all_nopic`), as
    collections.toml names it. `path` is the dated name in its links
    (`kochwiki.org_de_all_nopic_2026-10`), which `books.name` takes."""

    kiwix: str
    path: str
    title: str
    language: str  # deu, eng
    summary: str


def books(base_url: str, *, timeout: float = 30.0) -> list[Book]:
    """The books kiwix-serve holds. Raises OSError when it cannot be reached."""
    with urllib.request.urlopen(f"{base_url}/catalog/v2/entries?count=500", timeout=timeout) as response:
        root = ET.fromstring(response.read())
    found = []
    for entry in root.iter(f"{_ATOM}entry"):
        text = lambda tag: (entry.findtext(f"{_ATOM}{tag}") or "").strip()  # noqa: E731
        links = [link.get("href", "") for link in entry.iter(f"{_ATOM}link") if link.get("type") == "text/html"]
        path = next((href.removeprefix("/content/") for href in links if href.startswith("/content/")), "")
        if path:
            kiwix = f"{text('name')}_{text('flavour')}" if text("flavour") else text("name")
            found.append(Book(kiwix, path, text("title"), text("language"), text("summary")))
    return found


def search(base_url: str, pattern: str, *, language: str = "", book: str = "",
           timeout: float = 30.0) -> list[Hit]:
    """The articles that match `pattern`, the article named like the search first.

    The search is in one `book` (its path), or in all books of one `language` (`deu`, `eng`).

    Raises OSError when kiwix-serve cannot be reached. A refused search
    (HTTP 400: no book in that language, or no such book) is an empty answer.
    """
    scope = {"books.name": book} if book else {"books.filter.lang": language}
    query = urllib.parse.urlencode({"pattern": pattern, "format": "xml", "pageLength": PAGE_LENGTH, **scope})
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
        if link and _is_article(title, link):
            hits.append(Hit(title, link, (item.findtext("book/title") or "").strip()))
    return sorted(hits, key=lambda hit: (_is_dictionary(hit.link), _title_rank(hit.title, pattern)))


def _is_dictionary(link: str) -> bool:
    """True for a Wiktionary entry. It explains a word, not the thing: "Zebra"
    in Wiktionary is a definition, the encyclopedia's "Zebras" says why they have stripes."""
    return "/wiktionary_" in link


def _is_article(title: str, link: str) -> bool:
    """False for pages that list, classify or name a person of a Q&A site, for
    disambiguation pages, and for titles in a script no family member reads
    (Wiktionary has every word in every language)."""
    return not (_NOT_ARTICLES.match(title) or _DISAMBIGUATION.search(title)
                or "questions/tagged" in link or "/users/" in link or not _LATIN.search(title))


def _title_rank(title: str, pattern: str) -> int:
    """0 when the title is the search, 1 when the search holds the title as words, else 2."""
    title, pattern = title.lower(), pattern.lower()
    if title == pattern or _plural(title, pattern):
        return 0
    words = re.findall(r"\w+", pattern)
    named = re.search(rf"(?<!\w){re.escape(title)}(?!\w)", pattern) or any(_plural(title, w) for w in words)
    return 1 if named else 2


def _plural(title: str, pattern: str) -> bool:
    """True when one is the other with a plural ending: "Zebras" and "Zebra", "Tomaten" and "Tomate"."""
    short, long = sorted((title, pattern), key=len)
    return len(short) > 3 and long.startswith(short) and long[len(short):] in ("s", "n", "en", "e", "es")


def top_hits(lists: list[list[Hit]], keep: int) -> list[Hit]:
    """`keep` hits from several searches, each search's best first, no article twice.

    The merge is round robin. One search's tenth hit is worth less than
    another's first, and every search must be heard.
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
