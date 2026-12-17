"""Making the folder match collections.toml: download what is missing, delete what is off.

One pass over the file. An enabled collection with no complete file is
downloaded, newest from the Kiwix catalog.

A disabled collection's files are deleted, because they are a public
download and not family data. That includes a half download (`.part`).
Wikipedia alone is 18.6 GB. A collection that already has its file is not
looked up at all. A run with an unchanged file therefore reaches no
network. A failure of one collection does not stop the others.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .catalog import CATALOG_URL, CatalogError, latest_zim
from .download import DownloadError, fetch
from .library import part_files, read_collections, size_text, zim_files


@dataclass
class Report:
    """What a pass did: collection ids downloaded, files deleted, bytes freed, one line per failure."""

    downloaded: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    freed: int = 0
    failed: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.downloaded or self.deleted)


def reconcile(folder: Path, settings: dict, say: Callable[[str], None] = lambda line: None) -> Report:
    """Make `folder` match its collections file, telling `say` what happens.

    `settings` is stack.toml's `[knowledge]` table: `catalog_url` and
    `retry_wait` (seconds), both optional. Raises ValueError for a
    collections file that is wrong (`read_collections`).
    """
    report = Report()
    for collection in read_collections(folder):
        have = zim_files(folder, collection)
        if not collection.enabled:
            for path in [*have, *part_files(folder, collection)]:
                report.freed += path.stat().st_size
                path.unlink()
                report.deleted.append(path.name)
                say(f"Deleted {path.name} ({collection.id} is off).")
        elif not have:
            _download(folder, collection, settings, report, say)
    return report


def _download(folder: Path, collection, settings: dict, report: Report, say) -> None:
    try:
        zim = latest_zim(settings.get("catalog_url", CATALOG_URL), collection.kiwix)
        say(f"Downloading {collection.id}: {zim.filename} ({size_text(zim.size)}) ...")
        fetch(zim.url, folder / zim.filename, size=zim.size, wait=float(settings.get("retry_wait", 5)))
    except (CatalogError, DownloadError) as error:
        report.failed.append(f"{collection.id}: {error}")
        say(f"{collection.id}: {error}")
        return
    report.downloaded.append(collection.id)
    say(f"Downloaded {collection.id}.")
