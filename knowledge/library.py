"""The collections file and the ZIM files on disk: what is enabled, what is there.

`collections.toml` decides what the server holds. The extension ships a
copy. `on_install` puts it in `<data_dir>/knowledge/` once. The family edits
that copy, and an update of the extension never replaces it.

A collection's file is `<kiwix>_<yyyy>-<mm>.zim` (Kiwix's naming). A
download in progress is `<file>.zim.part`. The `*.zim` of kiwix-serve does
not match it. Pure code on files: no network, no Docker.
"""

from __future__ import annotations

import re
import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

COLLECTIONS_FILE = "collections.toml"
# The copy the extension ships, next to this file.
SHIPPED = Path(__file__).resolve().parent / COLLECTIONS_FILE

# The first comment line above a table: its download size, "# 18.6 GB".
_SIZE = re.compile(r"^#\s*(~?[\d.,]+\s*[KMGT]B)\s*$")


@dataclass(frozen=True)
class Collection:
    """One table of collections.toml."""

    id: str
    enabled: bool
    kiwix: str
    contains: str
    answers: str
    download_size: str  # the comment above the table, "" when it has none


def knowledge_dir(config: dict) -> Path:
    """The folder of ZIM files and collections.toml, from a command's `config`."""
    return Path(config["data_dir"]) / "knowledge"


def install_collections(folder: Path, shipped: Path) -> bool:
    """Create `folder` and copy the shipped collections file into it unless
    the family's copy exists. True when it copied.

    The folder is made here because the container's bind mount would create
    it owned by root.
    """
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / COLLECTIONS_FILE
    if target.exists():
        return False
    shutil.copyfile(shipped, target)
    return True


def read_collections(folder: Path) -> list[Collection]:
    """The collections of `folder`'s file, in file order.

    Raises ValueError when the file does not parse or a table misses `kiwix`.
    The message names the file and the collection. A typo must not read as
    "nothing enabled", because `sync` would then delete every file.
    """
    path = folder / COLLECTIONS_FILE
    try:
        text = path.read_text(encoding="utf-8")
        tables = tomllib.loads(text)
    except FileNotFoundError:
        raise ValueError(f"{path} does not exist: reinstall with `stack extensions add knowledge`") from None
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path} does not parse: {error}") from None
    sizes = _sizes(text)
    found = []
    for name, table in tables.items():
        if not isinstance(table, dict) or not table.get("kiwix"):
            raise ValueError(f"{path}: collection [{name}] has no `kiwix` name")
        found.append(Collection(
            id=name, enabled=table.get("enabled") is True, kiwix=table["kiwix"],
            contains=table.get("contains", ""), answers=table.get("answers", ""),
            download_size=sizes.get(name, "")))
    return found


def _sizes(text: str) -> dict[str, str]:
    """Each table's download size: the size comment right above its header."""
    sizes, last = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if match := _SIZE.match(line):
            last = match.group(1)
        elif header := re.match(r"^\[([^\]]+)\]", line):
            sizes[header.group(1).strip()] = last
            last = ""
        elif line and not line.startswith("#"):
            last = ""
    return sizes


def zim_files(folder: Path, collection: Collection) -> list[Path]:
    """The complete ZIM files of `collection` in `folder`, oldest first.
    A `.part` file is not complete and is not listed."""
    pattern = re.compile(rf"^{re.escape(collection.kiwix)}_\d{{4}}-\d{{2}}\w*\.zim$")
    return sorted(p for p in folder.glob("*.zim") if pattern.match(p.name))


def part_files(folder: Path, collection: Collection) -> list[Path]:
    """The unfinished downloads (`.zim.part`) of `collection` in `folder`.

    `sync` resumes them while the collection is on and deletes them when it is off.
    """
    pattern = re.compile(rf"^{re.escape(collection.kiwix)}_\d{{4}}-\d{{2}}\w*\.zim\.part$")
    return sorted(p for p in folder.glob("*.part") if pattern.match(p.name))


def size_text(size: int) -> str:
    """A size as people read it: 12 MB, 1.6 GB."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000 or unit == "GB":
            return f"{value:.0f} {unit}" if value >= 10 or unit == "B" else f"{value:.1f} {unit}"
        value /= 1000
    raise AssertionError("unreachable")
