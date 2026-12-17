"""The Kiwix catalog: which file is the newest of a collection.

`opds.library.kiwix.org` lists every book as an Atom entry with a `name`
(`klexikon_de_all`), a `flavour` (`nopic`) and a download link. A
collection's `kiwix` setting is the two joined (`klexikon_de_all_nopic`),
or the name alone for a book without a flavour. The link ends in `.meta4`,
the mirror list. The same address without it redirects to a mirror.
Standard library only: it runs on the host.
"""

from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass

ATOM = "{http://www.w3.org/2005/Atom}"
CATALOG_URL = "https://opds.library.kiwix.org"
_ACQUISITION = "http://opds-spec.org/acquisition/open-access"


class CatalogError(Exception):
    """The catalog cannot say: the one line the caller is shown."""


@dataclass(frozen=True)
class Zim:
    """The newest file of a collection: where to get it, its name and its size in bytes."""

    url: str
    filename: str
    size: int


def latest_zim(catalog_url: str, kiwix: str, *, timeout: float = 30.0) -> Zim:
    """The newest file of the book `kiwix`, or CatalogError saying why not."""
    entries = []
    # A book with a flavour is found by its name without it.
    for name in dict.fromkeys([kiwix, kiwix.rsplit("_", 1)[0]]):
        entries = [e for e in _entries(catalog_url, name, timeout) if e[0] == kiwix]
        if entries:
            break
    if not entries:
        raise CatalogError(f"The Kiwix catalog has no book named {kiwix}. Check `kiwix` in collections.toml.")
    _, updated, url, size = max(entries, key=lambda e: e[1])
    return Zim(url=url, filename=urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1], size=size)


def _entries(catalog_url: str, name: str, timeout: float) -> list[tuple[str, str, str, int]]:
    """The catalog's entries for `name` as (full name, updated, download url, size)."""
    query = urllib.parse.urlencode({"name": name, "count": 50})
    url = f"{catalog_url.rstrip('/')}/catalog/v2/entries?{query}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            root = ET.fromstring(response.read())
    except (OSError, ET.ParseError) as error:
        raise CatalogError(f"Cannot read the Kiwix catalog at {catalog_url} ({error}). Try again later.") from None
    found = []
    for entry in root.iter(f"{ATOM}entry"):
        flavour = entry.findtext(f"{ATOM}flavour") or ""
        full = entry.findtext(f"{ATOM}name", "") + (f"_{flavour}" if flavour else "")
        for link in entry.iter(f"{ATOM}link"):
            if link.get("rel") == _ACQUISITION:
                href = (link.get("href") or "").removesuffix(".meta4")
                found.append((full, entry.findtext(f"{ATOM}updated", ""), href, int(link.get("length") or 0)))
    return found
