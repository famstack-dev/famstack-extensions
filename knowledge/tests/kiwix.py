"""kiwix-serve, stood in for the knowledge extension's tests: its catalog, search and articles on `httpserver`.

The bot runner reaches kiwix-serve at `stack-knowledge-serve:8080` on the
stack network (`KNOWLEDGE_URL`). A test names `httpserver` for that
address (`stack.serves`).

`Kiwix` answers there as kiwix-serve 3.8 does:
`/catalog/v2/entries` (the Atom feed of the books it holds), `/search` (the
XML feed of the hits) and `/content/...`.

A search looks in one book
(`books.name`) or in one language (`books.filter.lang`). It finds the articles
that hold one of its words. They come in the order the test gave them,
because kiwix-serve ranks by full text and not by title. An unknown book or a language without a book gets
HTTP 400. Every article is made up.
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
    path: str  # after /content/: the book's dated name, then the page
    book: str  # the collection's title
    language: str  # deu or eng
    paragraphs: tuple[str, ...]

    @property
    def link(self) -> str:
        return f"/content/{self.path}"

    @property
    def book_path(self) -> str:
        return self.path.split("/", 1)[0]

    @property
    def html(self) -> str:
        body = "".join(f"<p>{p}</p>" for p in self.paragraphs)
        return (f'<html><body><div id="mw-content-text">{body}'
                f'<table><tr><td>Tabelle ohne Antwort</td></tr></table></div>'
                f'<div id="catlinks">Kategorien</div></body></html>')


SKY = Article("Himmel", "klexikon_de_all_nopic_2026-11/Himmel", "Klexikon", "deu", (
    "Der Himmel ist der Raum über der Erde, den wir sehen, wenn wir nach oben schauen.",
    "Am Tag ist der Himmel blau, weil die Luft das blaue Licht der Sonne stärker streut als das rote.",
))
RAINBOW = Article("Regenbogen", "klexikon_de_all_nopic_2026-11/Regenbogen", "Klexikon", "deu", (
    "Ein Regenbogen entsteht, wenn Sonnenlicht in Regentropfen in seine Farben zerlegt wird.",
))
CATEGORY = Article("Kategorie:Himmel", "klexikon_de_all_nopic_2026-11/Kategorie:Himmel", "Klexikon", "deu", (
    "Seiten in dieser Kategorie über den Himmel.",
))
BUTTON = Article("How to sew a button?", "crafts.stackexchange.com_en_all_2026-10/questions/1/how-to-sew-a-button",
                 "Arts & Crafts Q&A", "eng", (
    "Use a spacer so the button sits a little above the fabric, then sew through each hole.",
))

RADIO = Article("Radio Regenbogen", "wikipedia_de_all_nopic_2026-10/Radio_Regenbogen", "Wikipedia", "deu", (
    "Radio Regenbogen ist ein privater Hörfunksender. Der Name Regenbogen steht für Vielfalt.",
))
RAINBOW_PAGES = Article("Regenbogen (Begriffsklärung)", "wikipedia_de_all_nopic_2026-10/Regenbogen_(Begriffsklärung)",
                        "Wikipedia", "deu", ("Regenbogen steht für: ein Naturschauspiel, einen Radiosender.",))
RAINBOW_ARTICLE = Article("Regenbogen", "wikipedia_de_all_nopic_2026-10/Regenbogen", "Wikipedia", "deu", (
    "Ein Regenbogen ist ein farbiger Bogen, der entsteht, wenn Sonnenlicht von Regentropfen gebrochen wird.",
))
ZEBRA_WORD = Article("Zebra", "wiktionary_de_all_nopic_2026-10/Zebra", "Wiktionary", "deu", (
    "Zebra, Substantiv: ein afrikanisches Pferd mit schwarz-weißen Streifen.",
))
ZEBRAS = Article("Zebras", "klexikon_de_all_nopic_2026-11/Zebras", "Klexikon", "deu", (
    "Zebras haben Streifen. Forscher meinen, die Streifen halten Fliegen ab, die ein Zebra stechen.",
))

# The catalog's name and flavour of a book, from its dated path: kiwix-serve
# lists "klexikon_de_all" and "nopic" for "klexikon_de_all_nopic_2026-11".
_FLAVOURS = ("nopic", "mini", "maxi")


def _catalog_entry(path: str, articles: list[Article]) -> str:
    kiwix = re.sub(r"_\d{4}-\d{2}\w*$", "", path)
    name, _, flavour = kiwix.rpartition("_") if kiwix.rsplit("_", 1)[-1] in _FLAVOURS else (kiwix, "", "")
    first = next(a for a in articles if a.book_path == path)
    return (f"<entry><title>{escape(first.book)}</title><summary>{escape(first.book)} offline</summary>"
            f"<language>{first.language}</language><name>{name}</name><flavour>{flavour}</flavour>"
            f'<link type="text/html" href="/content/{path}" /></entry>')


class Kiwix:
    """kiwix-serve on the test's `httpserver`, holding `articles`.

    A test changes them with `holds`. The catalog lists the books of every
    article it ever held, as a book stays on the server when a search finds
    nothing in it. Each search's parameters are in `searches`."""

    def __init__(self, httpserver, articles: list[Article]):
        self._httpserver = httpserver
        self._articles = list(articles)
        self._known = list(articles)
        httpserver.expect_request("/catalog/v2/entries").respond_with_handler(self._catalog)
        httpserver.expect_request("/search").respond_with_handler(self._search)
        httpserver.expect_request(re.compile(r"^/content/")).respond_with_handler(self._content)

    def holds(self, *articles: Article) -> None:
        """From now on kiwix-serve holds only `articles`, in this order of full-text rank."""
        self._articles = list(articles)
        self._known += [a for a in articles if a not in self._known]

    def searches(self) -> list[dict]:
        """The parameters of each search, oldest first."""
        return [dict(request.args) for request, _ in self._httpserver.log if request.path == "/search"]

    def _catalog(self, request):
        paths = list(dict.fromkeys(a.book_path for a in self._known))
        entries = "".join(_catalog_entry(p, self._known) for p in paths)
        return Response(f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>',
                        content_type="application/atom+xml")

    def _search(self, request):
        book, language = request.args.get("books.name", ""), request.args.get("books.filter.lang", "")
        known = {a.book_path for a in self._known}
        if book and book not in known:
            return Response("No such book", status=400)
        if not book and (language not in {a.language for a in self._known} or "|" in language):
            return Response("No book in that language", status=400)
        words = [w for w in re.findall(r"\w{4,}", request.args.get("pattern", "").lower())]
        found = [a for a in self._articles if (a.book_path == book if book else a.language == language)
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
