"""`stack knowledge ask`, as a family member runs it.

Each test runs `./stack knowledge ask` as a process in a made-up instance. The
model, kiwix-serve and the catalog are stood in on `httpserver` (`conftest.py`,
`kiwix.py`). The model's first answer is the plan of the lookup, its second the answer.
"""

from __future__ import annotations

import json

from kiwix import (BUTTON, CATEGORY, KIWIX, RADIO, RAINBOW, RAINBOW_ARTICLE, RAINBOW_PAGES, SKY, ZEBRA_WORD,
                   ZEBRAS)


def plan(*picks: tuple[str, list[str]]) -> str:
    """The model's plan: the collections it picks, each with its searches."""
    return json.dumps({"search": [{"in": place, "words": words} for place, words in picks]})


SEARCHES = plan(("klexikon", ["Himmel blau", "Himmel Licht"]))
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
    assert first["url"].startswith("http://") and ":42110/content/klexikon_de_all_nopic_2026-11/Himmel" in first["url"]


def test_the_model_reads_the_passage_and_not_the_page_furniture(stack, kiwix, model):
    """Given an article with a table. When a person asks. Then the model's prompt holds
    the article's text and not the table."""
    model.answers(SEARCHES, ANSWER)

    ask(stack)

    prompt = model.requests[-1][-1]["content"]
    assert "blaue Licht der Sonne" in prompt and "Tabelle ohne Antwort" not in prompt


def test_the_plan_lists_the_collections_the_server_holds_with_their_language(stack, kiwix, model):
    """Given a German and an English collection. When a person asks. Then the plan's prompt
    names each with its language and what it answers, from collections.toml."""
    kiwix.holds(SKY, BUTTON)
    model.answers(SEARCHES, ANSWER)

    ask(stack)

    prompt = model.requests[0][-1]["content"]
    assert "- klexikon (German): Klexikon, an encyclopedia for children, in German. Simple explanations" in prompt
    assert "- crafts (English): Questions and answers about arts and crafts, in English. How to sew" in prompt
    assert "English words for an English collection" in prompt


def test_each_picked_collection_is_searched_on_its_own(stack, kiwix, model):
    """Given a plan that picks the crafts Q&A for a German question. When a person asks.
    Then kiwix-serve gets the plan's English searches in that book only, and its article answers."""
    kiwix.holds(SKY, BUTTON)
    model.answers(plan(("crafts", ["sew button", "button"])), "Nähe durch jedes Loch [1].")

    ran = ask(stack, "Wie nähe ich einen Knopf an?")

    assert [(s["books.name"], s["pattern"]) for s in kiwix.searches()] == [
        ("crafts.stackexchange.com_en_all_2026-10", "sew button"), ("crafts.stackexchange.com_en_all_2026-10", "button")]
    assert [s["title"] for s in ran.json["sources"]] == ["How to sew a button?"]


def test_wikipedia_gets_one_search_when_the_plan_leaves_it_out(stack, kiwix, model):
    """Given a plan that picks only the children's encyclopedia. When a person asks. Then
    Wikipedia gets the plan's first German search too, because a wrong pick would lose the answer."""
    kiwix.holds(SKY, RAINBOW_ARTICLE)
    model.answers(plan(("klexikon", ["Regenbogen"])), ANSWER)

    ran = ask(stack, "Wie entsteht ein Regenbogen?")

    assert [s["books.name"] for s in kiwix.searches()] == [
        "klexikon_de_all_nopic_2026-11", "wikipedia_de_all_nopic_2026-10"]
    assert "Wikipedia" in {s["book"] for s in ran.json["sources"]}


def test_a_collection_named_as_the_list_writes_it_is_searched(stack, kiwix, model):
    """Given a plan that copies the list's line ("klexikon (German)") and names it twice.
    When a person asks. Then the collection is searched once with the first searches."""
    model.answers(plan(("klexikon (German)", ["Himmel blau"]), ("klexikon", ["Himmel"])), ANSWER)

    ask(stack)

    assert [s["pattern"] for s in kiwix.searches()] == ["Himmel blau"]


def test_a_collection_the_server_does_not_hold_is_skipped(stack, kiwix, model):
    """Given a plan that names a collection the server does not hold. When a person asks.
    Then only the held collection is searched."""
    model.answers(plan(("ifixit", ["display"]), ("klexikon", ["Himmel blau"])), ANSWER)

    ran = ask(stack)

    assert [s["books.name"] for s in kiwix.searches()] == ["klexikon_de_all_nopic_2026-11"]
    assert ran.json["sources"][0]["title"] == "Himmel"


def test_without_a_plan_the_question_is_searched_in_each_language(stack, kiwix, model):
    """Given a model whose plan is not JSON. When a person asks. Then the question itself is
    searched once in each language the server holds."""
    kiwix.holds(SKY, BUTTON)
    model.answers("Ich würde im Lexikon nachsehen.", ANSWER)

    ran = ask(stack)

    assert sorted(s["books.filter.lang"] for s in kiwix.searches()) == ["deu", "eng"]
    assert {s["pattern"] for s in kiwix.searches()} == {"Warum ist der Himmel blau?"}
    assert ran.json["sources"][0]["title"] == "Himmel"


def test_the_article_named_like_the_search_comes_first(stack, kiwix, model):
    """Given kiwix-serve ranks a radio station and a disambiguation page above the article.
    When a person asks. Then the article comes first and the disambiguation page is no source."""
    kiwix.holds(RADIO, RAINBOW_PAGES, RAINBOW_ARTICLE)
    model.answers(plan(("wikipedia", ["Regenbogen"])), "Sonnenlicht wird gebrochen [1][2].")

    titles = [s["title"] for s in ask(stack, "Wie entsteht ein Regenbogen?").json["sources"]]

    assert titles == ["Regenbogen", "Radio Regenbogen"]


def test_a_dictionary_entry_comes_after_the_article(stack, kiwix, model):
    """Given a dictionary entry "Zebra" ranked above the article "Zebras". When a person asks.
    Then the article comes first, because a dictionary explains the word and not the thing."""
    kiwix.holds(ZEBRA_WORD, ZEBRAS)
    model.answers("no plan", "Die Streifen halten Fliegen ab [1].")

    ran = ask(stack, "Zebra")

    assert [s["title"] for s in ran.json["sources"]] == ["Zebras"]


def test_only_the_cited_sources_go_back(stack, kiwix, model):
    """Given two articles and an answer that cites the second. When a person asks. Then only the second is listed."""
    kiwix.holds(SKY, RAINBOW)
    model.answers(plan(("klexikon", ["Himmel Regenbogen Licht"])), "Das Licht wird zerlegt [2].")

    ran = ask(stack, "Licht")

    assert [s["n"] for s in ran.json["sources"]] == [2]


def test_an_answer_that_cites_nothing_keeps_every_source(stack, kiwix, model):
    """Given an answer without a citation. When a person asks. Then every article read is listed."""
    kiwix.holds(SKY, RAINBOW)
    model.answers(plan(("klexikon", ["Himmel Regenbogen Licht"])), "Licht ist bunt.")

    assert len(ask(stack, "Licht").json["sources"]) == 2


def test_the_prompt_asks_for_the_closest_article_when_none_has_the_answer(stack, kiwix, model):
    """Given a close article. When a person asks. Then the model is told to name the
    closest article if none holds the answer."""
    model.answers(SEARCHES, "Das steht nicht drin. Am nächsten kommt der Artikel Himmel [1].")

    ran = ask(stack)

    assert "name the closest article" in model.requests[-1][0]["content"]
    assert "in 80 to 150 words" in model.requests[-1][0]["content"]
    assert "Himmel" in ran.json["answer"]


def test_nothing_that_matches_gives_no_sources(stack, kiwix, model):
    """Given no article that matches. When a person asks. Then the answer says nothing
    matches and there are no sources."""
    kiwix.holds()
    model.answers(plan(("klexikon", ["Xylophon"])), "Dazu steht nichts in den Artikeln.")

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
    assert "Himmel" in ran.out and "/content/klexikon_de_all_nopic_2026-11/Himmel" in ran.out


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
    model.answers(plan(("crafts", ["sew button"])), "Sew through each hole [1].")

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
    model.answers(plan(("klexikon", ["Himmel Regenbogen Licht"])), ANSWER)

    assert len(ask(stack, "Licht", "--sources", "1").json["sources"]) == 1


def test_the_text_for_people_shows_the_answer_and_the_links(stack, kiwix, model):
    """Given an answer. When a person asks without `--json`. Then the screen shows the
    answer and the numbered links."""
    model.answers(SEARCHES, ANSWER)

    ran = stack.run("knowledge", "ask", "Warum ist der Himmel blau?")

    assert ran.code == 0, ran
    assert ANSWER in ran.out and "[1] Himmel" in ran.out and ":42110/content/" in ran.out
