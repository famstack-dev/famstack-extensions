"""stack knowledge list: what the house's collections hold and what they can answer.

    stack knowledge list
      klexikon  12 MB, 2026-11
        Contains: Klexikon, an encyclopedia for children, in German.
        Answers:  Simple explanations of everyday things.

      Off: wikipedia (18.6 GB), diy (2.1 GB), ...

Each enabled collection shows its size on disk and the date of its file.
One that is enabled but not downloaded says to run `stack knowledge sync`.
Each disabled one shows what it would download. Change the choice in
collections.toml, then sync.
"""

HELP = "List the offline collections: what each holds, what it answers, its size"

import re

from ..library import SHIPPED, install_collections, knowledge_dir, read_collections, size_text, zim_files


def run(args, stacklet, config):
    if args and args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return {}
    folder = knowledge_dir(config)
    install_collections(folder, SHIPPED)
    try:
        collections = read_collections(folder)
    except ValueError as error:
        return {"error": str(error)}
    enabled, disabled = [], []
    for collection in collections:
        if not collection.enabled:
            disabled.append({"id": collection.id, "download_size": collection.download_size})
            continue
        files = zim_files(folder, collection)
        enabled.append({
            "id": collection.id, "contains": collection.contains, "answers": collection.answers,
            "size_bytes": sum(f.stat().st_size for f in files),
            "date": max((re.search(r"_(\d{4}-\d{2})", f.name).group(1) for f in files), default=""),
            "downloaded": bool(files)})
    answer = {"enabled": enabled, "disabled": disabled}
    print(_text(answer))
    return answer


def _text(answer: dict) -> str:
    blocks = []
    for c in answer["enabled"]:
        state = f"{size_text(c['size_bytes'])}, {c['date']}" if c["downloaded"] else "not downloaded: run `stack knowledge sync`"
        blocks.append(f"  {c['id']}  {state}\n    Contains: {c['contains']}\n    Answers:  {c['answers']}")
    if not blocks:
        blocks.append("  No collection is enabled. Edit collections.toml, then: stack knowledge sync")
    off = ", ".join(f"{c['id']} ({c['download_size'] or '?'})" for c in answer["disabled"])
    return "\n" + "\n\n".join(blocks) + (f"\n\n  Off: {off}\n" if off else "\n")
