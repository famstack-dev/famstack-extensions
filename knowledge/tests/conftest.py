"""The knowledge extension's tests: the lane's fixtures, plus kiwix-serve and the Kiwix catalog.

The extension lane (`script/test extension knowledge`, from a famstack
checkout) gives every test `model` and `httpserver`. This file replaces its
`stack`. The extension's `on_install` downloads the first collections when it
runs. The instance must therefore name the stand-in catalog in
`[knowledge] catalog_url` (and a retry wait of 0) before `stack up`. The file
also adds `kiwix` (`kiwix.py`) and `catalog` (`catalog.py`). Nothing here reaches
the real network.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest
from catalog import Catalog
from kiwix import KIWIX, RAINBOW, SKY, Kiwix

from tests.extensions.instance import Extension, installed
from tests.lanes.extension import extension_of


@pytest.fixture
def catalog(httpserver) -> Catalog:
    """The Kiwix catalog and its downloads."""
    return Catalog(httpserver)


@pytest.fixture
def stack(tmp_path, request, httpserver, catalog) -> Iterator[Extension]:
    """knowledge installed and up in a made-up instance whose Kiwix catalog is `catalog`."""
    with installed(tmp_path, extension_of(request.path), up=False) as running:
        toml = running.instance / "stack.toml"
        toml.write_text(toml.read_text() + f'\n[knowledge]\ncatalog_url = "{catalog.url}"\nretry_wait = 0\n')
        running.up()
        running.serves(KIWIX, httpserver)
        yield running


@pytest.fixture
def kiwix(stack, httpserver) -> Kiwix:
    """kiwix-serve, holding two made-up Klexikon articles."""
    return Kiwix(httpserver, [SKY, RAINBOW])


@pytest.fixture
def folder(stack) -> Path:
    """The instance's `<data_dir>/knowledge`: collections.toml and the ZIM files."""
    data_dir = tomllib.loads((stack.instance / "stack.toml").read_text())["core"]["data_dir"]
    return Path(data_dir) / "knowledge"


def enable(folder: Path, collection: str, on: bool = True) -> None:
    """Set `enabled` of one collection in the family's copy of collections.toml."""
    path = folder / "collections.toml"
    lines, inside = path.read_text().splitlines(), False
    for i, line in enumerate(lines):
        if line.startswith("["):
            inside = line.strip() == f"[{collection}]"
        elif inside and line.startswith("enabled"):
            lines[i] = f"enabled  = {str(on).lower()}"
    path.write_text("\n".join(lines) + "\n")
