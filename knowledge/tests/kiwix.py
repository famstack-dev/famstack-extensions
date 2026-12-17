"""kiwix-serve, stood in for the knowledge extension's tests: its search and its articles on `httpserver`.

The bot runner reaches kiwix-serve at `stack-knowledge-serve:8080` on the
stack network (`KNOWLEDGE_URL`). A test names `httpserver` for that
address (`stack.serves`), and `Kiwix` answers `/search` (the XML feed
kiwix-serve 3.8 sends) and `/content/...` there. A search finds the
articles of the language asked for that hold one of its words. A language
without a book gets HTTP 400, as kiwix-serve answers. Every article is made up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.sax.saxutils import escape

from werkzeug.wrappers import Response

KIWIX = "stack-knowledge-serve:8080"


@dataclass(frozen=True)
class Article:
    title: str
    path: str  # after /content/
    book: str  # the collection's title
    language: str  # deu or eng
    paragraphs: tuple[str, ...]

    @property
    def link(self) -> str:
        return f"/content/{self.path}"

    @property
    def html(self) -> str:
        body = "".join(f"<p>{p}</p>" for p in self.paragraphs)
        return (f'<html><body><div id="mw-content-text">{body}'
                f'<table><tr><td>Tabelle ohne Antwort</td></tr></table></div>'
                f'<div id="catlinks">Kategorien</div></body></html>')


SKY = Article("Himmel", "klexikon_de_all_nopic/Himmel", "Klexikon", "deu", (
    "Der Himmel ist der Raum über der Erde, den wir sehen, wenn wir nach oben schauen.",
    "Am Tag ist der Himmel blau, weil die Luft das blaue Licht der Sonne stärker streut als das rote.",
))
RAINBOW = Article("Regenbogen", "klexikon_de_all_nopic/Regenbogen", "Klexikon", "deu", (
    "Ein Regenbogen entsteht, wenn Sonnenlicht in Regentropfen in seine Farben zerlegt wird.",
))
CATEGORY = Article("Kategorie:Himmel", "klexikon_de_all_nopic/Kategorie:Himmel", "Klexikon", "deu", (
    "Seiten in dieser Kategorie über den Himmel.",
))
BUTTON = Article("How to sew a button?", "crafts.stackexchange.com_en_all/questions/1/how-to-sew-a-button",
                 "Arts & Crafts Q&A", "eng", (
    "Use a spacer so the button sits a little above the fabric, then sew through each hole.",
))


class Kiwix:
    """kiwix-serve on the test's `httpserver`, holding `articles`.

    A test changes them with `holds` and `no_books_in`. Each search's parameters are in `searches`."""

    def __init__(self, httpserver, articles: list[Article]):
        self._httpserver = httpserver
        self._articles = list(articles)
        self._no_books: set[str] = set()
        httpserver.expect_request("/search").respond_with_handler(self._search)
        httpserver.expect_request(re.compile(r"^/content/")).respond_with_handler(self._content)

    def holds(self, *articles: Article) -> None:
        """From now on kiwix-serve holds only `articles`."""
        self._articles = list(articles)

    def no_books_in(self, language: str) -> None:
        """No collection is in `language`: a search for it is refused (HTTP 400)."""
        self._no_books.add(language)

    def searches(self) -> list[dict]:
        """The parameters of each search, oldest first."""
        return [dict(request.args) for request, _ in self._httpserver.log if request.path == "/search"]

    def _search(self, request):
        language = request.args.get("books.filter.lang", "")
        if language in self._no_books or "|" in language:
            return Response("No book in that language", status=400)
        words = [w for w in re.findall(r"\w{4,}", request.args.get("pattern", "").lower())]
        found = [a for a in self._articles if a.language == language
                 and any(w in (a.title + " ".join(a.paragraphs)).lower() for w in words)]
        items = "".join(
            f"<item><title>{escape(a.title)}</title><link>{escape(a.link)}</link>"
            f"<description>{escape(a.paragraphs[0])}</description>"
            f"<book><title>{escape(a.book)}</title></book></item>" for a in found)
        return Response(f'<?xml version="1.0"?><rss version="2.0"><channel><title>Search</title>{items}'
                        f"</channel></rss>", content_type="application/xml")

    def _content(self, request):
        for article in self._articles:
            if article.link == request.path:
                return Response(article.html, content_type="text/html; charset=utf-8")
        return Response("Not found", status=404)
