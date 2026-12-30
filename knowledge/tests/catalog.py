"""The Kiwix catalog and its download server, stood in for the knowledge extension's tests.

`sync` reads the catalog's OPDS feed (`/catalog/v2/entries?name=...`) for the
newest file of a collection, then downloads it from the link in the entry.
`Catalog` answers both on `httpserver`. The feed has the real catalog's Atom
shape: a `name`, a `flavour` and an acquisition link ending in `.meta4`. The
file itself comes with HTTP Range, because a resumed download depends on it.
A file is made-up bytes, and kiwix-serve is not run here. The stand-in is the
address in the instance's `[knowledge] catalog_url`.

kiwix-serve (`kiwix.py`) answers on the same `httpserver` and has a catalog
at the same path. `sync` always asks this one for a `name`, `ask` asks
kiwix-serve's for all its books. The name in the query tells them apart.
"""

from __future__ import annotations

import re

from pytest_httpserver.httpserver import QueryMatcher
from werkzeug.wrappers import Response

# kiwix setting (name and flavour) -> file name. Each book's content is
# its own name repeated. A wrong file then shows in a comparison.
FILES = {
    "klexikon_de_all_nopic": "klexikon_de_all_nopic_2026-11.zim",
    "kochwiki.org_de_all_nopic": "kochwiki.org_de_all_nopic_2026-10.zim",
    "diy.stackexchange.com_en_all": "diy.stackexchange.com_en_all_2026-10.zim",
    "wikibooks_de_all_nopic": "wikibooks_de_all_nopic_2026-10.zim",
}


def content_of(kiwix: str) -> bytes:
    return ((kiwix + "|") * 2000).encode()


class _ByName(QueryMatcher):
    """Matches a query that asks for a book by its `name`."""

    def get_comparing_values(self, request_query_string: bytes) -> tuple[bool, bool]:
        return (b"name=" in request_query_string, True)


class Catalog:
    """The catalog and its downloads on the test's `httpserver`."""

    def __init__(self, httpserver):
        self.url = f"http://{httpserver.host}:{httpserver.port}"
        self._httpserver = httpserver
        self._breaks_after: int | None = None
        httpserver.expect_request("/catalog/v2/entries", query_string=_ByName()).respond_with_handler(self._entries)
        httpserver.expect_request(re.compile(r"^/zim/")).respond_with_handler(self._download)

    def breaks_after(self, size: int | None) -> None:
        """A download is cut off after `size` bytes of its file, as a broken connection does.

        None serves files whole again."""
        self._breaks_after = size

    def requests(self, prefix: str) -> list:
        """The requests so far to paths that start with `prefix`, oldest first."""
        return [r for r, _ in self._httpserver.log if r.path.startswith(prefix)]

    def _entries(self, request):
        name = request.args.get("name", "")
        entries = ""
        for kiwix, filename in FILES.items():
            book, _, flavour = kiwix.rpartition("_") if kiwix.endswith("_nopic") else (kiwix, "", "")
            if name != book:
                continue
            flavour_tag = f"<flavour>{flavour}</flavour>" if flavour else ""
            size = len(content_of(kiwix))
            entries += (f"<entry><title>{book}</title><updated>2026-11-05T00:00:00Z</updated>"
                        f"<name>{book}</name>{flavour_tag}"
                        f'<link rel="http://opds-spec.org/acquisition/open-access" type="application/x-zim" '
                        f'href="{self.url}/zim/{filename}.meta4" length="{size}" /></entry>')
        return Response(f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">{entries}</feed>',
                        content_type="application/atom+xml")

    def _download(self, request):
        filename = request.path.removeprefix("/zim/")
        kiwix = next((k for k, f in FILES.items() if f == filename), None)
        if kiwix is None:
            return Response("Not found", status=404)
        data = content_of(kiwix)
        start = 0
        if match := re.match(r"bytes=(\d+)-", request.headers.get("Range", "")):
            start = int(match.group(1))
        body = data[start:]
        status = 206 if start else 200
        headers = {"Content-Length": str(len(body))}
        if start:
            headers["Content-Range"] = f"bytes {start}-{len(data) - 1}/{len(data)}"
        if self._breaks_after is not None:
            body = body[: max(0, self._breaks_after - start)]
        return Response(body, status=status, headers=headers, content_type="application/x-zim")
