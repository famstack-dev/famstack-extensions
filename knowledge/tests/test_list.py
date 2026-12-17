"""`stack knowledge list`, as a family member runs it.

Each test runs `./stack knowledge list` as a process against knowledge
installed in a made-up instance (`conftest.py`): Klexikon and Kochwiki are
enabled and downloaded, as the install leaves them.
"""

from __future__ import annotations

from conftest import enable


def test_each_enabled_collection_says_what_it_holds_and_answers(stack, folder):
    """Given the first install. When a person runs `list`. Then each enabled
    collection shows what it contains and what it can answer, with its size and date."""
    ran = stack.run("knowledge", "list", "--json")

    assert ran.code == 0, ran
    klexikon, kochwiki = ran.json["enabled"]
    assert klexikon["id"] == "klexikon" and "children" in klexikon["contains"]
    assert klexikon["answers"] and klexikon["date"] == "2026-11"
    assert klexikon["size_bytes"] > 0
    assert kochwiki["id"] == "kochwiki"


def test_the_text_for_people_names_the_contents_and_the_disabled_download_sizes(stack, folder):
    """Given the first install. When a person runs `list`. Then the screen has
    each enabled collection's contents and one line for the disabled ones, each with its download size."""
    ran = stack.run("knowledge", "list")

    assert ran.code == 0, ran
    assert "Contains: Klexikon" in ran.out and "Answers:" in ran.out
    assert "wikipedia (18.6 GB)" in ran.out


def test_an_enabled_collection_without_a_file_says_to_sync(stack, folder):
    """Given a collection just switched on. When a person runs `list`. Then it is
    shown as not downloaded and the line names the command that downloads it."""
    enable(folder, "diy")

    ran = stack.run("knowledge", "list")

    assert ran.code == 0, ran
    assert "not downloaded" in ran.out and "stack knowledge sync" in ran.out


def test_a_part_file_is_not_a_collection(stack, folder):
    """Given only a half-downloaded file for an enabled collection. When a person
    runs `list`. Then the collection counts as not downloaded."""
    enable(folder, "diy")
    (folder / "diy.stackexchange.com_en_all_2026-10.zim.part").write_bytes(b"half")

    ran = stack.run("knowledge", "list", "--json")

    diy = next(c for c in ran.json["enabled"] if c["id"] == "diy")
    assert diy["downloaded"] is False
