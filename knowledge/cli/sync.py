"""stack knowledge sync: make the downloaded files match collections.toml.

    stack knowledge sync
      Downloading klexikon: klexikon_de_all_nopic_2026-11.zim (12 MB) ...
      Downloaded klexikon.
      Deleted wikibooks_de_all_nopic_2026-10.zim (wikibooks is off).
      Freed 2.8 GB.

An enabled collection with no file is downloaded from the Kiwix catalog.
A break in the download is resumed. A disabled collection's file is deleted.
Then kiwix-serve restarts, because it reads its files at start. A run with
nothing to change reaches no network and restarts nothing. It runs on the
host, because the downloads are big and need the host's disk.
"""

HELP = "Download the enabled collections and delete the disabled ones"

import subprocess

from ..library import SHIPPED, install_collections, knowledge_dir, size_text
from ..reconcile import reconcile

SERVER = "stack-knowledge-serve"


def run(args, stacklet, config):
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return {}
    folder = knowledge_dir(config)
    install_collections(folder, SHIPPED)
    try:
        report = reconcile(folder, config["stack"].get("knowledge") or {}, say=print)
    except ValueError as error:
        return {"error": str(error)}
    if report.freed:
        print(f"Freed {size_text(report.freed)}.")
    if report.changed:
        _restart()
    elif not report.failed:
        print("Nothing to change: the files match collections.toml.")
    answer = {"downloaded": report.downloaded, "deleted": report.deleted, "freed_bytes": report.freed}
    if report.failed:
        answer["error"] = "; ".join(report.failed)
    return answer


def _restart() -> None:
    """kiwix-serve reads its files at start, so it restarts to serve the new ones."""
    done = subprocess.run(["docker", "restart", SERVER], capture_output=True, text=True)
    if done.returncode == 0:
        print("Restarted the server: the changes are served.")
    else:
        print("The server is not running. Start it to serve the changes: stack up knowledge")
