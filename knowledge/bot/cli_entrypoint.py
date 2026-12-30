"""The knowledge extension's work in the bot runner: `ask`.

`stack knowledge ask` (`cli/ask.py`) starts this file in core's bot runner
as `python /extensions/knowledge/bot/cli_entrypoint.py ask <question...>`,
with the stacklet's settings (`stack.bot_runner.call_stacklet`). It answers
JSON on stdout, which the host command renders for people or prints as it
is for `--json`. A failure is one line on stderr and exit 1.

    ask <question...> [--sources N]
        {"question", "answer", "sources": [{n, title, url, book}]}

The loop has three steps. The model plans the lookup: the collections that
fit, and keyword searches for each in its language. Kiwix-serve searches each
collection on its own. The passages of the top articles go to one more model
call, and only the articles the answer cites go back.

It runs here and not on the host, for the reasons `web` gives. The bot
runner has one LLM client, with the settings a local model needs to answer
and not deliberate. Article text is untrusted input, and a container is the
place for it. The host is stdlib-only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, "/app")  # stack.*, which core mounts there

from stack.stacklet_code import import_stacklets  # noqa: E402

import_stacklets([Path(__file__).resolve().parents[2]])

from stack.ai.client import LLM, LLMError  # noqa: E402

from stacklets.knowledge.ask import (  # noqa: E402
    DEFAULT_SOURCES, Lookup, Place, Source, answer_prompt, cited, fallback, parse_plan, places_of, plan_prompt,
    with_general)
from stacklets.knowledge.library import SHIPPED, read_collections  # noqa: E402
from stacklets.knowledge.passages import passages  # noqa: E402
from stacklets.knowledge.search import article, books, search, top_hits  # noqa: E402

MAX_ANSWER_TOKENS = 600
MAX_PLAN_TOKENS = 250
MODEL_TIMEOUT_S = 180.0


class Refused(Exception):
    """A command that cannot answer: the one line the caller is shown."""


def _words(argv: list[str]) -> tuple[str, int]:
    parser = argparse.ArgumentParser(prog="stack knowledge ask", add_help=False)
    parser.add_argument("words", nargs="*")
    parser.add_argument("--sources", type=int, default=DEFAULT_SOURCES)
    opts = parser.parse_args(argv)
    question = " ".join(opts.words).strip()
    if not question:
        raise Refused('usage: stack knowledge ask "<question>" [--sources N]')
    return question, max(1, opts.sources)


def _places(base: str) -> list[Place]:
    """The collections the server holds, described by the collections.toml the extension ships.

    The shipped file and not the family's copy: the bot runner reads the
    extension's folder, and the descriptions are the same in both."""
    try:
        return places_of(books(base), read_collections(SHIPPED.parent))
    except OSError:
        raise Refused("Search needs the knowledge stacklet running: stack up knowledge") from None


async def _searches(llm: LLM, question: str, places: list[Place]) -> list[Lookup]:
    """The model's plan for `question` plus one Wikipedia search, or the question itself
    in each language when the model cannot be reached or plans no search."""
    try:
        answer = await llm.complete("queries", plan_prompt(question, places), temperature=0.0,
                                    max_tokens=MAX_PLAN_TOKENS, timeout=MODEL_TIMEOUT_S)
    except LLMError:
        answer = ""
    planned = parse_plan(answer, places)
    return with_general(planned, places) if planned else fallback(question, places)


def _sources(base: str, lookups: list[Lookup], count: int) -> list[Source]:
    """Search each, merge, and read the passages of the top `count` articles."""
    public = os.environ["KNOWLEDGE_PUBLIC_URL"].rstrip("/")
    try:
        found = [search(base, s.words, language=s.language, book=s.book) for s in lookups]
        terms = sorted({w.lower() for s in lookups for w in re.findall(r"\w{4,}", s.words)})
        return [Source(n=n, title=hit.title, url=f"{public}{hit.link}", book=hit.book,
                       text=passages(article(base, hit.link), terms))
                for n, hit in enumerate(top_hits(found, count), start=1)]
    except OSError:
        raise Refused("Search needs the knowledge stacklet running: stack up knowledge") from None


async def run_ask(argv: list[str]) -> dict:
    """Keyword searches, articles, one answer. When the model fails the
    sources still go back: the family can read the articles itself."""
    question, count = _words(argv)
    base = os.environ["KNOWLEDGE_URL"]
    places = _places(base)
    llm = LLM.from_env(namespace="knowledge")
    try:
        sources = _sources(base, await _searches(llm, question, places), count)
        listed = [{k: v for k, v in asdict(s).items() if k != "text"} for s in sources]
        try:
            answer = (await llm.complete("ask", answer_prompt(question, sources), temperature=0.0,
                                         max_tokens=MAX_ANSWER_TOKENS, timeout=MODEL_TIMEOUT_S)).strip()
        except LLMError as e:
            return {"question": question, "answer": None, "sources": listed,
                    "error": f"Could not reach the model ({e}). The sources are what the collections hold."}
    finally:
        await llm.aclose()
    return {"question": question, "answer": answer, "sources": cited(answer, listed)}


def main(argv: list[str]) -> int:
    try:
        match argv[:1]:
            case ["ask"]:
                answer = asyncio.run(run_ask(argv[1:]))
            case _:
                raise Refused("commands: ask")
    except Refused as refused:
        print(refused, file=sys.stderr)
        return 1
    print(json.dumps(answer, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
