"""The agent's view of the web commands: `cli/status.toml` matches the commands.

An agent's runtime reads `cli/status.toml` for the kind of a command and the
status line to show while it runs. A command without an entry counts as a
change. The runtime then says "Done." after a search. These tests keep the
file and the commands in step.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "cli"


def _entries() -> dict:
    return tomllib.loads((CLI / "status.toml").read_text(encoding="utf-8"))


def _commands() -> set[str]:
    return {p.stem for p in CLI.glob("*.py") if not p.stem.startswith("_")}


def test_every_command_has_an_entry_and_every_entry_is_a_command():
    assert set(_entries()) == _commands()


def test_every_entry_is_a_live_read():
    for name, entry in _entries().items():
        assert entry.get("kind") == "live", name
        # famstack ignores the former key `read`. Only `kind` makes an entry a read.
        assert "read" not in entry, name


def test_every_status_line_names_the_search_in_both_languages():
    for name, entry in _entries().items():
        assert entry.get("takes") == "rest", name
        assert "{rest}" in entry["en"] and "{rest}" in entry["de"], name
