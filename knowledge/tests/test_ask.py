"""`stack knowledge ask`, as a family member runs it.

Each test runs `./stack knowledge ask` as a process in a made-up instance. The
model, kiwix-serve and the catalog are stood in on `httpserver` (`conftest.py`,
`kiwix.py`). The model's first answer is the searches, its second the answer.
"""

from __future__ import annotations

import json

from kiwix import BUTTON, CATEGORY, KIWIX, RAINBOW, SKY

SEARCHES = json.dumps({"de": ["Himmel blau", "Himmel Licht"], "en": ["sky blue", "sky light"]})
ANSWER = "Der Himmel ist blau, weil die Luft das blaue Licht stärker streut [1]."


def ask(stack, question="Warum ist der Himmel blau?", *more):
    return stack.run("knowledge", "ask", question, *more, "--json")


def test_an_answer_comes_with_numbered_sources_that_link_to_the_house(stack, kiwix, model):
    """Given an article that holds the answer. When a person asks. Then the answer comes
    with numbered sources whose links lead to the house's own kiwix-serve."""
    model.answers(SEARCHES, ANSWER)

    ran = ask(stack)

    assert ran.code == 0, ran
    assert ran.json["answer"] == ANSWER
    first = ran.json["sources"][0]
    assert first["n"] == 1 and first["title"] == "Himmel" and first["book"] == "Klexikon"
    assert first["url"].startswith("http://") and ":42110/content/klexikon_de_all_nopic/Himmel" in first["url"]


def test_the_model_reads_the_passage_and_not_the_page_furniture(stack, kiwix, model):
    """Given an article with a table. When a person asks. Then the model's prompt holds
    the article's text and not the table."""
    model.answers(SEARCHES, ANSWER)

    ask(stack)

    prompt = model.requests[-1][-1]["content"]
    assert "blaue Licht der Sonne" in prompt and "Tabelle ohne Antwort" not in prompt


def test_each_language_is_searched_on_its_own(stack, kiwix, model):
    """Given a question. When a person asks. Then kiwix-serve gets two German and two
    English searches. Each is for one language, because kiwix-serve refuses two in one request."""
    model.answers(SEARCHES, ANSWER)

    ask(stack)

    languages = [s["books.filter.lang"] for s in kiwix.searches()]
    assert sorted(languages) == ["deu", "deu", "eng", "eng"]


def test_a_language_without_a_book_is_skipped(stack, kiwix, model):
    """Given no English collection. When a person asks. Then the German articles answer anyway."""
    kiwix.no_books_in("eng")
    model.answers(SEARCHES, ANSWER)

    ran = ask(stack)

    assert ran.code == 0, ran
    assert {s["book"] for s in ran.json["sources"]} == {"Klexikon"}


def test_the_prompt_asks_for_the_closest_article_when_none_has_the_answer(stack, kiwix, model):
    """Given a close article. When a person asks. Then the model is told to name the
    closest article if none holds the answer."""
    model.answers(SEARCHES, "Das steht nicht drin. Am nächsten kommt der Artikel Himmel [1].")

    ran = ask(stack)

    assert "name the closest article" in model.requests[-1][0]["content"]
    assert "Himmel" in ran.json["answer"]


def test_the_keyword_step_asks_for_the_exact_article_title(stack, kiwix, model):
    """Given a question. When a person asks. Then the model is told to spell a related
    term as the exact article title, because a near spelling ("Ray-Streuung") misses the article."""
    model.answers(SEARCHES, ANSWER)

    ask(stack)

    assert "exact title of the article" in model.requests[0][-1]["content"]


def test_nothing_that_matches_gives_no_sources(stack, kiwix, model):
    """Given no article that matches. When a person asks. Then the answer says nothing
    matches and there are no sources."""
    kiwix.holds()
    model.answers(json.dumps({"de": ["Xylophon"], "en": []}), "Dazu steht nichts in den Artikeln.")

    ran = ask(stack, "Was ist ein Xylophon?")

    assert ran.code == 0, ran
    assert ran.json["sources"] == [] and ran.json["answer"].startswith("Dazu steht nichts")
    assert "(no articles found)" in model.requests[-1][-1]["content"]


def test_an_unreachable_model_gives_one_error_line_and_the_sources(stack, kiwix, model):
    """Given a model that refuses. When a person asks. Then the command fails with one
    line about the model and the sources are still listed."""
    model.refuses(500)

    ran = stack.run("knowledge", "ask", "Warum ist der Himmel blau?")

    assert ran.code == 1, ran
    assert "Could not reach the model" in ran.out + ran.err
    assert "Himmel" in ran.out and "/content/klexikon_de_all_nopic/Himmel" in ran.out


def test_a_model_that_refuses_returns_sources_and_no_answer_as_json(stack, kiwix, model):
    """Given a model that refuses. When a program asks with `--json`. Then the answer is
    null, the error is set and the sources are there."""
    model.refuses(500)

    ran = ask(stack)

    assert ran.code == 1, ran
    assert ran.json["answer"] is None and ran.json["error"] and ran.json["sources"]


def test_kiwix_down_says_to_start_the_stacklet(stack, kiwix, model):
    """Given kiwix-serve is down. When a person asks. Then the command says to run `stack up knowledge`."""
    model.answers(SEARCHES, ANSWER)
    stack.stopped(KIWIX)

    ran = stack.run("knowledge", "ask", "Warum ist der Himmel blau?")

    assert ran.code == 1, ran
    assert "stack up knowledge" in ran.out + ran.err


def test_an_english_question_is_answered_in_english(stack, kiwix, model):
    """Given an English question. When a person asks. Then the prompt carries the
    question and the rule to answer in the language of the question."""
    kiwix.holds(BUTTON)
    model.answers(json.dumps({"de": [], "en": ["sew button"]}), "Sew through each hole [1].")

    ran = ask(stack, "How do I sew a button?")

    prompt = model.requests[-1]
    assert "How do I sew a button?" in prompt[-1]["content"]
    assert "Answer in the language the question was asked in" in prompt[0]["content"]
    assert ran.json["sources"][0]["book"] == "Arts & Crafts Q&A"


def test_category_pages_are_not_sources(stack, kiwix, model):
    """Given a category page next to an article. When a person asks. Then only the article is a source."""
    kiwix.holds(SKY, CATEGORY)
    model.answers(SEARCHES, ANSWER)

    assert [s["title"] for s in ask(stack).json["sources"]] == ["Himmel"]


def test_the_number_of_sources_can_be_set(stack, kiwix, model):
    """Given two matching articles. When a person asks for one source. Then there is one."""
    model.answers(json.dumps({"de": ["Himmel Regenbogen Licht"], "en": []}), ANSWER)

    assert len(ask(stack, "Licht", "--sources", "1").json["sources"]) == 1


def test_the_text_for_people_shows_the_answer_and_the_links(stack, kiwix, model):
    """Given an answer. When a person asks without `--json`. Then the screen shows the
    answer and the numbered links."""
    model.answers(SEARCHES, ANSWER)

    ran = stack.run("knowledge", "ask", "Warum ist der Himmel blau?")

    assert ran.code == 0, ran
    assert ANSWER in ran.out and "[1] Himmel" in ran.out and ":42110/content/" in ran.out
