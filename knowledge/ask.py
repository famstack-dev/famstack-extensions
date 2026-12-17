"""The two prompts of `ask` and the source list: the pure half, no network, no model.

`ask` makes two model calls. The first turns the question into keyword
searches. The raw question finds little ("Warum ist der Himmel blau"
finds hits, none useful). Its nouns and a related term ("Rayleigh-Streuung")
find the article. The call asks for German and English searches together,
because the collections of one house are in both languages. Kiwix-serve
cannot search both in one request.

The second call answers from the articles' text only, with the rules of
`web ask`. It names the closest article when none holds the answer. The
family then gets a lead and not a bare refusal. The bot runner runs it
(`bot/cli_entrypoint.py`).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass

DEFAULT_SOURCES = 5


@dataclass(frozen=True)
class Source:
    """One article, numbered so the answer can cite it."""

    n: int
    title: str
    url: str
    book: str
    text: str


def queries_prompt(question: str) -> str:
    return (
        "Turn this question into keyword searches for offline wikis, in German and in English. "
        "Nouns and key terms only, no question words. For each language: the main term first, then a "
        "related term an article would use instead (a synonym, the technical name, a similar dish). "
        "Write a related term as the exact title of the article, in its exact spelling "
        "(\"Rayleigh-Streuung\", not \"Ray-Streuung\"). "
        'Answer with JSON only: {"de": ["...", "..."], "en": ["...", "..."]}\n\n'
        f"Question: {question.strip()}")


def parse_queries(answer: str) -> dict[str, list[str]] | None:
    """The searches of the model's answer: `{"de": [...], "en": [...]}`, two at most for each language.

    Returns None when the answer holds none. The caller then searches the question itself."""
    try:
        found = json.loads(answer[answer.index("{"): answer.rindex("}") + 1])
    except ValueError:
        return None
    if not isinstance(found, dict):
        return None
    searches = {lang: [q.strip() for q in found.get(lang) or [] if isinstance(q, str) and q.strip()][:2]
                for lang in ("de", "en")}
    return searches if any(searches.values()) else None


_RULES = """\
Answer the question using only the numbered articles below.
Today is {today}.

Rules:
- Use only what the articles say. Do not add facts from your own knowledge.
- If they do not contain the answer, say so plainly in one sentence, and name the closest \
article if one is close.
- Cite the articles you used by number, like [1] or [2][3].
- Be brief: a few sentences. A recipe may list its ingredients and steps.
- Answer in the language the question was asked in."""


def answer_prompt(question: str, sources: list[Source], *, today: dt.date | None = None) -> str:
    """The rules, the numbered articles, then the question again.

    The question comes last because a model attends to what came last."""
    blocks = "\n\n".join(f"[{s.n}] {s.title} ({s.book})\n{s.text}" for s in sources) or "(no articles found)"
    rules = _RULES.format(today=(today or dt.date.today()).isoformat())
    return f"{rules}\n\nArticles:\n\n{blocks}\n\nQuestion: {question.strip()}"
