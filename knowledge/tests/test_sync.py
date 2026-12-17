"""`stack knowledge sync`, as a family member runs it, and the first download of `stack up`.

Each test runs `./stack knowledge sync` as a process against knowledge
installed in a made-up instance (`conftest.py`), with the Kiwix catalog and
its downloads stood in. The files are made-up bytes in the instance's data
dir. The server is not running here: `sync` says so and still does the files.
"""

from __future__ import annotations

from catalog import FILES, content_of
from conftest import enable

KLEXIKON = FILES["klexikon_de_all_nopic"]
KOCHWIKI = FILES["kochwiki.org_de_all_nopic"]
DIY = FILES["diy.stackexchange.com_en_all"]


def test_the_install_puts_the_first_two_collections_in_place(stack, folder):
    """Given a new install. When `stack up` ran its first time. Then the family's
    collections file is there and Klexikon and Kochwiki are downloaded: the
    server never starts on an empty folder."""
    assert (folder / "collections.toml").is_file()
    assert sorted(p.name for p in folder.glob("*.zim")) == sorted([KLEXIKON, KOCHWIKI])
    assert (folder / KLEXIKON).read_bytes() == content_of("klexikon_de_all_nopic")


def test_an_enabled_collection_is_downloaded(stack, folder, catalog):
    """Given a collection enabled in the file. When `sync` runs. Then its newest
    file is in the folder, complete and under a name kiwix-serve serves (`*.zim`),
    and the server restarts to read it."""
    enable(folder, "diy")

    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 0, ran
    assert ran.json["downloaded"] == ["diy"]
    assert (folder / DIY).read_bytes() == content_of("diy.stackexchange.com_en_all")
    assert list(folder.glob("*.part")) == []


def test_a_disabled_collection_is_deleted_and_the_freed_space_is_said(stack, folder):
    """Given a collection disabled in the file. When `sync` runs. Then its file is
    deleted and no longer served. The command says how much space it freed."""
    enable(folder, "klexikon", on=False)

    ran = stack.run("knowledge", "sync")

    assert ran.code == 0, ran
    assert not (folder / KLEXIKON).exists()
    assert (folder / KOCHWIKI).exists()
    assert "Freed" in ran.out


def test_a_half_download_of_a_disabled_collection_is_deleted_and_counted(stack, folder):
    """Given a half download of a collection that is off. When `sync` runs. Then the
    `.part` file is deleted. The freed space counts its bytes."""
    part = folder / "wikibooks_de_all_nopic_2026-10.zim.part"
    part.write_bytes(b"x" * 5000)

    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 0, ran
    assert not part.exists()
    assert ran.json["deleted"] == [part.name] and ran.json["freed_bytes"] == 5000


def test_an_unchanged_file_downloads_and_deletes_nothing(stack, folder, catalog):
    """Given files that match the file. When `sync` runs. Then it reaches no
    network and changes nothing: the resting state costs nothing."""
    before = sorted(p.name for p in folder.glob("*.zim"))
    asked = len(catalog.requests("/"))

    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 0, ran
    assert ran.json["downloaded"] == [] and ran.json["deleted"] == []
    assert sorted(p.name for p in folder.glob("*.zim")) == before
    assert len(catalog.requests("/")) == asked


def test_a_download_that_breaks_off_is_not_served_and_the_next_sync_resumes_it(stack, folder, catalog):
    """Given a download cut off half way. When `sync` runs. Then it fails. The half
    file is a `.part` that `*.zim` does not match. The next `sync` continues it
    with a Range request instead of starting again."""
    enable(folder, "diy")
    size = len(content_of("diy.stackexchange.com_en_all"))
    catalog.breaks_after(size // 2)

    broke = stack.run("knowledge", "sync", "--json")

    assert broke.code == 1, broke
    assert (folder / f"{DIY}.part").is_file()
    assert not (folder / DIY).exists()

    catalog.breaks_after(None)
    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 0, ran
    assert (folder / DIY).read_bytes() == content_of("diy.stackexchange.com_en_all")
    assert not (folder / f"{DIY}.part").exists()
    ranges = [r.headers.get("Range") for r in catalog.requests("/zim/") if r.path.endswith(DIY)]
    assert ranges[-1] == f"bytes={size // 2}-"


def test_the_familys_choice_survives_a_sync(stack, folder):
    """Given a family's copy of the file with a collection switched on. When `sync`
    runs. Then the copy is kept: an update of the extension never replaces it."""
    enable(folder, "wikibooks")

    stack.run("knowledge", "sync")

    assert "enabled  = true" in (folder / "collections.toml").read_text().split("[wikibooks]")[1].split("[")[0]
    assert (folder / FILES["wikibooks_de_all_nopic"]).exists()


def test_a_collection_the_catalog_does_not_know_fails_alone(stack, folder):
    """Given one collection whose `kiwix` name the catalog does not have. When `sync`
    runs. Then the command fails naming it, and the other collections are still done."""
    enable(folder, "diy")
    enable(folder, "wikipedia")

    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 1, ran
    assert "wikipedia_de_all_nopic" in ran.json["error"]
    assert ran.json["downloaded"] == ["diy"]


def test_a_collections_file_that_does_not_parse_deletes_nothing(stack, folder):
    """Given a collections file with a typo. When `sync` runs. Then it refuses with
    a line that names the file, and no downloaded file is deleted."""
    (folder / "collections.toml").write_text("[klexikon\nenabled = true\n")

    ran = stack.run("knowledge", "sync", "--json")

    assert ran.code == 1, ran
    assert "collections.toml" in ran.json["error"]
    assert (folder / KLEXIKON).exists()
