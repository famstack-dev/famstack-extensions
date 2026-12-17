"""`passages`: which text of an article goes to the model. Pure code on made-up pages."""

from __future__ import annotations

from stacklets.knowledge.passages import passages

LEAD = "Der Himmel ist der Raum über der Erde, den wir sehen, wenn wir nach oben schauen. " * 3
SCATTER = "Das blaue Licht der Sonne wird in der Luft stärker gestreut als das rote Licht."
FILLER = "Dieser Absatz handelt von etwas ganz anderem und enthält keines der gesuchten Wörter."


def page(*paragraphs: str, extra: str = "") -> str:
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (f'<html><head><script>var x = "streut";</script></head><body><div id="mw-content-text">'
            f'{body}{extra}</div><div id="catlinks"><p>Kategorie: Streuung und Licht im Himmel</p></div></body></html>')


def test_the_lead_comes_first_and_then_the_paragraphs_with_a_search_term():
    """Given a long article. When its passages are taken for `streut`. Then the lead is
    first. The paragraph with the term follows. Unrelated paragraphs are left out."""
    lead = [LEAD] * 2
    text = passages(page(*lead, FILLER, SCATTER), ["gestreut"], lead=100)

    assert text.startswith("Der Himmel ist der Raum")
    assert SCATTER in text
    assert FILLER not in text


def test_a_table_a_footnote_and_a_script_are_not_text():
    """Given an article with a table, a footnote mark and a script. When its passages
    are taken. Then none of their words are in the text."""
    extra = "<table><tr><td>Tabellenzelle Streuung</td></tr></table>"
    text = passages(page(f"{LEAD}<sup>[1] Fußnote</sup>", extra=extra), ["streuung"])

    assert "Tabellenzelle" not in text and "Fußnote" not in text and "var x" not in text


def test_text_after_the_article_is_cut_off():
    """Given the category footer after the article. When its passages are taken for a
    term that only the footer holds. Then the footer is not in the text."""
    assert "Kategorie" not in passages(page(LEAD), ["streuung"])


def test_the_text_has_a_limit():
    """Given an article of a hundred paragraphs that all hold the term. When its
    passages are taken. Then they are at most 3,000 characters."""
    many = [f"{SCATTER} Absatz {i}." for i in range(100)]

    assert len(passages(page(*many), ["gestreut"])) <= 3000


def test_html_entities_are_text():
    """Given an article with `&amp;` and `&auml;`. When its passages are taken, then
    they read as the characters."""
    text = passages(page("Käse &amp; Br&auml;tzel sind gut für alle zusammen am Tisch"), [])

    assert "Käse & Brätzel sind gut" in text
