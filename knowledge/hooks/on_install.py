"""on_install: put the family's collections file in place, then download the first collections.

Runs once, on the first `stack up knowledge`. The shipped `collections.toml`
is copied to `<data_dir>/knowledge/` only when the family has no copy there.
An update of the extension then never replaces their choice.

The file enables
Klexikon and Kochwiki (40 MB), because kiwix-serve must not start on an empty
folder. The download is a `sync` pass without the restart, because the
container does not exist yet. A failed download, for example with no
internet, does not fail the install. `stack knowledge sync` retries it.
"""

from pathlib import Path

from ..library import COLLECTIONS_FILE, SHIPPED, install_collections
from ..reconcile import reconcile


def run(ctx):
    folder = Path(ctx.env["KNOWLEDGE_DATA_DIR"])
    if install_collections(folder, SHIPPED):
        ctx.step(f"Collections file: {folder / COLLECTIONS_FILE}")
    try:
        report = reconcile(folder, ctx.stack.config.get("knowledge") or {}, say=ctx.step)
    except ValueError as error:
        ctx.warn(str(error))
        return
    for problem in report.failed:
        ctx.warn(f"{problem} Retry with: stack knowledge sync")
