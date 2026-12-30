"""The two prompts of `ask` and the source list: the pure half, no network, no model.

`ask` makes two model calls. The first plans the lookup: it picks the
collections that fit the question and writes keyword searches for each, in
that collection's language. The raw question finds little ("Warum ist der
Himmel blau" finds hits, none useful). Its nouns and a related term
("Rayleigh-Streuung") find the article.

A house holds German and English
collections. A German question often belongs in an English one ("Wie
schärfe ich einen Stechbeitel?" in the woodworking Q&A). Only the
collections that fit are searched, because the answer reads five articles.
A garden Q&A about lemon trees must not take a place in an answer about Lisbon.

The second call answers from the articles' text only, with the rules of
`web ask`. It names the closest article when none holds the answer. The
family then gets a lead and not a bare refusal. The bot runner runs it
(`bot/cli_entrypoint.py`).
"""

from __future__ import annotations

import datetime as dt
import json
import re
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


LANGUAGE_NAMES = {"deu": "German", "eng": "English"}
# A plan names at most this many collections, with at most two searches each.
MAX_PLACES = 3
MAX_SEARCHES = 2


@dataclass(frozen=True)
class Place:
    """One collection the server holds, as the plan sees it.

    `id` is its name in collections.toml (`kochwiki`). `answers` says what
    it holds and answers. `book` is its path for `books.name`."""

    id: str
    language: str  # deu, eng
    answers: str
    book: str


@dataclass(frozen=True)
class Lookup:
    """One keyword search: in one `book` (its path), or in all books of `language` when `book` is ""."""

    words: str
    language: str
    book: str = ""


def places_of(books, collections) -> list[Place]:
    """The served `books` (search.Book) as places, named and described by `collections` (library.Collection).

    A book matches its collection by its catalog name or by its file name.
    The two differ for some books: "gardenology_en_all" serves the file
    "gardenology.org_en_all_2026-09". The description is what the collection
    contains and what it answers, because the subject decides the pick ("Questions
    and answers about woodworking" for a chisel). A book that collections.toml
    does not list keeps its catalog title and summary."""
    known = {c.kiwix: c for c in collections}
    found = []
    for book in books:
        collection = known.get(book.kiwix) or known.get(re.sub(r"_\d{4}-\d{2}\w*$", "", book.path))
        about = f"{collection.contains} {collection.answers}".strip() if collection else ""
        found.append(Place(id=collection.id if collection else book.kiwix, language=book.language,
                           answers=about or f"{book.title}: {book.summary}", book=book.path))
    return found


def plan_prompt(question: str, places: list[Place]) -> str:
    listed = "\n".join(f"- {p.id} ({LANGUAGE_NAMES.get(p.language, p.language)}): {p.answers}" for p in places)
    return (
        "Plan a lookup in offline wikis. The collections, with the language their articles are written in:\n"
        f"{listed}\n\n"
        f"Pick only the collections that fit the question, best first, at most {MAX_PLACES}; one or two is normal. "
        f"For each, give at most {MAX_SEARCHES} keyword searches written in that collection's language: English "
        "words for an English collection, even when the question is German. Nouns and key terms only, no question "
        "words. The main term first, then a related term an article would use instead (a synonym, the technical "
        "name, a similar dish). "
        'Answer with JSON only: {"search": [{"in": "<collection>", "words": ["...", "..."]}]}\n\n'
        f"Question: {question.strip()}")


def parse_plan(answer: str, places: list[Place]) -> list[Lookup]:
    """The searches of the model's plan, in its order, each in one collection.

    The name is read up to the first space, because a model often copies the
    list's line ("wikivoyage (German)"). A collection named twice keeps its first
    searches, and the server's collections only count. Returns [] when the
    answer holds no search. The caller then searches the question itself."""
    by_id = {p.id: p for p in places}
    try:
        plan = json.loads(answer[answer.index("{"): answer.rindex("}") + 1])
        picks = plan["search"]
    except (ValueError, KeyError, TypeError):
        return []
    found, seen = [], set()
    for pick in picks if isinstance(picks, list) else []:
        name = pick.get("in") if isinstance(pick, dict) else None
        place = by_id.get(name.strip().split(" ")[0].lower()) if isinstance(name, str) and name.strip() else None
        if place is None or place.id in seen or len(seen) == MAX_PLACES:
            continue
        seen.add(place.id)
        words = pick.get("words")
        for word in (words if isinstance(words, list) else [])[:MAX_SEARCHES]:
            if isinstance(word, str) and word.strip():
                found.append(Lookup(word.strip(), place.language, place.book))
    return found


def with_general(searches: list[Lookup], places: list[Place]) -> list[Lookup]:
    """`searches` plus one search in the general encyclopedia (Wikipedia) when the plan left it out.

    A wrong pick otherwise loses the answer: "Teilkasko" planned for the
    children's encyclopedia only finds no article, Wikipedia has one. The
    search is the plan's first one in the encyclopedia's language. It comes
    right after the first collection's searches. The merge keeps the first
    hits of the first searches, and a search at the end is never read."""
    general = next((p for p in places if p.id.startswith("wikipedia")), None)
    if general is None or any(s.book == general.book for s in searches):
        return searches
    word = next((s.words for s in searches if s.language == general.language), None)
    if not word:
        return searches
    first = sum(1 for s in searches if s.book == searches[0].book)
    return searches[:first] + [Lookup(word, general.language, general.book)] + searches[first:]


def fallback(question: str, places: list[Place]) -> list[Lookup]:
    """The question itself, searched once in each language the server holds: the plan failed."""
    return [Lookup(question, language) for language in sorted({p.language for p in places})]


_RULES = """\
Answer the question using only the numbered articles below.
Today is {today}.

Rules:
- Use only what the articles say. Do not add facts from your own knowledge.
- If they do not contain the answer, say so plainly in one sentence, and name the closest \
article if one is close.
- Cite the articles you used by number, like [1] or [2][3].
- Explain: first the short answer in one sentence, then the context that makes it understandable \
(how it works, why, an example from the articles), in 80 to 150 words. A recipe lists its ingredients, \
then its steps.
- Answer in the language the question was asked in."""


def answer_prompt(question: str, sources: list[Source], *, today: dt.date | None = None) -> str:
    """The rules, the numbered articles, then the question again.

    The question comes last because a model attends to what came last."""
    blocks = "\n\n".join(f"[{s.n}] {s.title} ({s.book})\n{s.text}" for s in sources) or "(no articles found)"
    rules = _RULES.format(today=(today or dt.date.today()).isoformat())
    return f"{rules}\n\nArticles:\n\n{blocks}\n\nQuestion: {question.strip()}"


def cited(answer: str, listed: list[dict]) -> list[dict]:
    """The sources the answer cites by number ([2] or [2][3]). All of them when it cites none.

    The search returns five articles, often some off the topic. Only the
    cited ones belong under the answer."""
    numbers = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    return [s for s in listed if s["n"] in numbers] or listed
