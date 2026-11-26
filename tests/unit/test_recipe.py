from __future__ import annotations

from pathlib import Path
import re
from typing import TYPE_CHECKING

import pytest

from doskeep import recipe
from doskeep.recipe import RecipeError

if TYPE_CHECKING:
    from conftest import RecipeWriter

pytestmark = pytest.mark.unit


def test_a_minimal_recipe_loads_with_every_default(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(write_recipe())

    assert loaded.id == "demo"
    assert loaded.run == recipe.Program(program="DEMO.EXE")
    assert loaded.version == "1.0"
    assert loaded.genre == "Game"
    assert loaded.license == "LicenseRef-Proprietary-Game-Data"
    assert loaded.homepage == "https://github.com/michal-b-bozek/doskeep"
    assert loaded.media == recipe.Media(type="tree")
    assert loaded.install is None
    assert loaded.setup is None
    assert loaded.maturity == "untested"
    assert loaded.dosbox_profiles == ()


def test_the_names_derived_from_the_id(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(write_recipe(id="dune2"))

    assert loaded.package_name == "doskeep-game-dune2"
    assert loaded.command == "doskeep-dune2"
    assert loaded.appstream_id == "io.github.michal_b_bozek.doskeep.dune2"


def test_the_long_name_is_shown_when_there_is_one(write_recipe: RecipeWriter) -> None:
    assert recipe.load(write_recipe()).display_name == "Demo"
    assert recipe.load(write_recipe(longname="Demo Deluxe")).display_name == (
        "Demo Deluxe"
    )


@pytest.mark.parametrize("bad", ["Dune", "-dune", "du ne", "../x", "dune_2", "é"])
def test_an_id_that_is_not_a_safe_name_is_refused(
    write_recipe: RecipeWriter, bad: str
) -> None:
    path = write_recipe(id=bad)

    with pytest.raises(
        RecipeError, match=rf"^{re.escape(str(path))}: id: must be lowercase"
    ):
        _ = recipe.load(path)


@pytest.mark.parametrize("key", ["id", "name", "summary"])
@pytest.mark.parametrize("value", [None, ""])
def test_a_required_field_left_out_or_blank_is_named(
    write_recipe: RecipeWriter, key: str, value: str | None
) -> None:
    path = write_recipe(**{key: value})

    with pytest.raises(
        RecipeError, match=rf"{re.escape(str(path))}: {key}: is required"
    ):
        _ = recipe.load(path)


def test_run_exec_is_required(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"run\.exec: is required"):
        _ = recipe.load(write_recipe(run=None))
    with pytest.raises(RecipeError, match=r"run\.exec: is required"):
        _ = recipe.load(write_recipe(run={"workdir": "GAME"}))


@pytest.mark.parametrize(
    ("fields", "field"),
    [
        ({"source": {"url": "https://example.com/game.zip"}}, "source.url"),
        ({"source": {"sha256": "ab" * 32}}, "source.sha256"),
        ({"source": {"referer": "https://example.com/"}}, "source.referer"),
        ({"checksum": "abc"}, "checksum"),
        ({"run": {"exec": "A.EXE", "args": "-x"}}, "run.args"),
        ({"provenance": {"tester": "Ada"}}, "provenance.tester"),
    ],
)
def test_an_unknown_field_is_refused(
    write_recipe: RecipeWriter, fields: dict[str, object], field: str
) -> None:
    path = write_recipe(**fields)

    with pytest.raises(
        RecipeError, match=rf"{re.escape(str(path))}: {field}: unknown field"
    ):
        _ = recipe.load(path)


def test_the_source_hint_is_kept(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(write_recipe(source={"hint": "The CD-ROM, as an image.\n"}))

    assert loaded.source_hint == "The CD-ROM, as an image."


def test_a_disc_game_needs_an_image_and_an_installer(
    write_recipe: RecipeWriter,
) -> None:
    with pytest.raises(RecipeError, match=r"media\.image: is required"):
        _ = recipe.load(write_recipe(media={"type": "disc"}))
    with pytest.raises(RecipeError, match=r"install\.exec: is required for a disc"):
        _ = recipe.load(write_recipe(media={"type": "disc", "image": "*.iso"}))


def test_a_disc_game_loads(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(
        write_recipe(
            media={"type": "disc", "image": "*.iso"},
            install={"exec": "INSTALL.EXE", "marker": "GAME\\GAME.EXE", "drive": "e"},
        )
    )

    assert loaded.media == recipe.Media(type="disc", image="*.iso")
    assert loaded.install == recipe.Install(
        program="INSTALL.EXE", marker="GAME\\GAME.EXE", drive="E"
    )


def test_an_install_block_needs_its_program_and_marker(
    write_recipe: RecipeWriter,
) -> None:
    disc = {"type": "disc", "image": "*.iso"}
    with pytest.raises(RecipeError, match=r"install\.exec: is required"):
        _ = recipe.load(write_recipe(media=disc, install={"marker": "X"}))
    with pytest.raises(RecipeError, match=r"install\.marker: is required"):
        _ = recipe.load(write_recipe(media=disc, install={"exec": "INSTALL.EXE"}))
    with pytest.raises(RecipeError, match=r"install\.drive: must be one drive"):
        _ = recipe.load(
            write_recipe(
                media=disc, install={"exec": "I.EXE", "marker": "X", "drive": "DD"}
            )
        )


def test_a_tree_game_with_an_installer_is_refused(write_recipe: RecipeWriter) -> None:
    # Refused before the block itself is read: one error, not two in turn.
    path = write_recipe(install={"marker": "GAME\\GAME.EXE"})

    with pytest.raises(RecipeError, match=r"install: is only for a disc game"):
        _ = recipe.load(path)


def test_a_setup_block_needs_its_program(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"setup\.exec: is required"):
        _ = recipe.load(write_recipe(setup={"workdir": "GAME"}))
    loaded = recipe.load(write_recipe(setup={"exec": "SETUP.EXE"}))
    assert loaded.setup == recipe.Program(program="SETUP.EXE")


def test_an_unknown_media_type_is_refused(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"media\.type: must be one of tree, disc"):
        _ = recipe.load(write_recipe(media={"type": "floppy"}))


@pytest.mark.parametrize("version", ["1.0-beta", "1 0", "v1:2"])
def test_a_version_a_package_cannot_carry_is_refused(
    write_recipe: RecipeWriter, version: str
) -> None:
    with pytest.raises(RecipeError, match=r"version: .* not a valid package version"):
        _ = recipe.load(write_recipe(version=version))


def test_a_homepage_with_a_space_is_refused(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"homepage: must be one address"):
        _ = recipe.load(write_recipe(homepage="https://example.com/my game"))


def test_a_whole_number_where_text_belongs_is_read_as_text(
    write_recipe: RecipeWriter,
) -> None:
    loaded = recipe.load(write_recipe(version=2, longname=2001))

    assert loaded.version == "2"
    assert loaded.longname == "2001"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("version", "010"),
        ("version", "1_0"),
        ("longname", "010"),
        ("longname", "1_0"),
        ("longname", "1:30"),
        ("longname", "0x10"),
    ],
)
def test_a_number_yaml_1_1_would_rewrite_reaches_text_as_written(
    write_recipe: RecipeWriter, key: str, value: str
) -> None:
    # YAML 1.1 reads 010 as 8, 1_0 as 10 and 1:30 as 90; doskeep reads text.
    path = write_recipe(
        f"id: demo\nname: D\nsummary: S\nrun:\n  exec: D.EXE\n{key}: {value}\n"
    )

    assert getattr(recipe.load(path), key) == value


def test_a_plain_decimal_year_is_still_a_number(write_recipe: RecipeWriter) -> None:
    path = write_recipe(
        "id: demo\nname: D\nsummary: S\nrun:\n  exec: D.EXE\nyear: 1992\n"
    )

    assert recipe.load(path).year == 1992


def test_a_year_in_another_base_is_refused(write_recipe: RecipeWriter) -> None:
    path = write_recipe(
        "id: demo\nname: D\nsummary: S\nrun:\n  exec: D.EXE\nyear: 0x7C8\n"
    )

    with pytest.raises(RecipeError, match=r"year: must be a whole number, not '0x7C8'"):
        _ = recipe.load(path)


@pytest.mark.parametrize("key", ["version", "longname"])
def test_a_decimal_number_where_text_belongs_is_refused(
    write_recipe: RecipeWriter, key: str
) -> None:
    # YAML reads `1.10` as the number 1.1, so the version would be wrong.
    path = write_recipe(
        f"id: demo\nname: D\nsummary: S\nrun:\n  exec: D.EXE\n{key}: 1.10\n"
    )

    with pytest.raises(
        RecipeError, match=rf"{key}: must be text, not the number 1.1"
    ) as raised:
        _ = recipe.load(path)

    assert str(raised.value).endswith(f'quote it as written, as in {key}: "1.10"')


def test_a_quoted_decimal_version_keeps_its_digits(write_recipe: RecipeWriter) -> None:
    path = write_recipe(
        'id: demo\nname: D\nsummary: S\nrun:\n  exec: D.EXE\nversion: "1.10"\n'
    )

    assert recipe.load(path).version == "1.10"


@pytest.mark.parametrize("key", ["license", "genre", "homepage", "version"])
def test_a_blank_field_takes_its_default(write_recipe: RecipeWriter, key: str) -> None:
    assert getattr(recipe.load(write_recipe(**{key: "  "})), key) == getattr(
        recipe.load(write_recipe()), key
    )


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("[a, b]\n", "expected a block of fields"),
        ("id: [\n", "invalid YAML"),
    ],
)
def test_a_file_that_is_not_a_recipe_is_reported(
    write_recipe: RecipeWriter, text: str, problem: str
) -> None:
    with pytest.raises(RecipeError, match=problem):
        _ = recipe.load(write_recipe(text))


def test_a_missing_or_unreadable_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(RecipeError, match="no such recipe"):
        _ = recipe.load(tmp_path / "absent.yaml")
    with pytest.raises(RecipeError, match="unreadable recipe"):
        _ = recipe.load(tmp_path)
    latin1 = tmp_path / "latin1.yaml"
    _ = latin1.write_bytes("name: Poli\xe9\n".encode("latin-1"))
    with pytest.raises(RecipeError, match="unreadable recipe"):
        _ = recipe.load(latin1)


@pytest.mark.parametrize(
    ("fields", "match"),
    [
        ({"run": "GAME.EXE"}, r"run: must be a block of fields, not str"),
        ({"run": ["GAME.EXE"]}, r"run: must be a block of fields, not a list"),
        (
            {"run": {"exec": ["A.EXE"]}},
            r"run\.exec: must be a single value, not a list",
        ),
        ({"provenance": {"media": {"kind": "cd"}}}, r"provenance\.media: .* a block"),
        ({"name": ["Demo"]}, r"name: must be text, not a list"),
        ({"name": True}, r"name: must be text, not bool"),
        ({"summary": "two\nlines"}, r"summary: must be one line"),
    ],
)
def test_a_value_of_the_wrong_shape_is_named(
    write_recipe: RecipeWriter, fields: dict[str, object], match: str
) -> None:
    with pytest.raises(RecipeError, match=match):
        _ = recipe.load(write_recipe(**fields))


@pytest.mark.parametrize(
    "year",
    [
        "nineteen",
        ".inf",
        "true",
        "1992.5",
        "1_992",
        "01992",
        "\u0661\u0669\u0669\u0662",
    ],
)
def test_a_year_that_is_not_a_whole_number_is_refused(
    write_recipe: RecipeWriter, year: str
) -> None:
    text = f"id: demo\nname: Demo\nsummary: S\nrun:\n  exec: D.EXE\nyear: {year}\n"

    with pytest.raises(RecipeError, match=r"year: must be a whole number"):
        _ = recipe.load(write_recipe(text))


@pytest.mark.parametrize("year", [0, -5])
def test_a_year_that_is_not_positive_is_refused(
    write_recipe: RecipeWriter, year: int
) -> None:
    with pytest.raises(
        RecipeError, match=rf"year: must be a year such as 1993, not {year}$"
    ):
        _ = recipe.load(write_recipe(year=year))


def test_a_year_loads(write_recipe: RecipeWriter) -> None:
    assert recipe.load(write_recipe(year=1992)).year == 1992
    assert recipe.load(write_recipe(year="1992")).year == 1992


def test_an_unknown_maturity_is_refused(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"maturity: must be one of untested"):
        _ = recipe.load(write_recipe(maturity="works"))


@pytest.mark.parametrize("maturity", ["plays", "verified"])
def test_a_claim_that_someone_played_it_must_say_who(
    write_recipe: RecipeWriter, maturity: str
) -> None:
    with pytest.raises(RecipeError, match=r"provenance\.verified-by: must say who"):
        _ = recipe.load(write_recipe(maturity=maturity))

    loaded = recipe.load(
        write_recipe(maturity=maturity, provenance={"verified-by": "Ada Lovelace"})
    )
    assert loaded.provenance == {"verified-by": "Ada Lovelace"}


def test_builds_needs_no_provenance(write_recipe: RecipeWriter) -> None:
    assert recipe.load(write_recipe(maturity="builds")).maturity == "builds"


@pytest.mark.parametrize(
    "answer", ["yes", "No", "TRUE", "off", "y", "null", "~", "", "2001", "1"]
)
def test_an_answer_that_names_nobody_is_not_a_name(answer: str) -> None:
    assert not recipe.names_somebody(answer)


@pytest.mark.parametrize("answer", ["Ada", "山田太郎", "Зоя", "ada2001"])
def test_a_name_in_any_script_names_somebody(answer: str) -> None:
    assert recipe.names_somebody(answer)


def test_profiles_may_be_a_list_or_one_name(write_recipe: RecipeWriter) -> None:
    assert recipe.load(write_recipe(dosbox_profiles=["a", " b "])).dosbox_profiles == (
        "a",
        "b",
    )
    assert recipe.load(write_recipe(dosbox_profiles=" ega ")).dosbox_profiles == (
        "ega",
    )


@pytest.mark.parametrize(
    ("profiles", "match"),
    [
        ({"a": 1}, "must be a list of names"),
        (["ok", {"a": 1}], "entries must be names"),
        (["../secret"], "bad entry '../secret'"),
        (["/etc/x"], "bad entry"),
        (["ega.conf"], r"the \.conf suffix is added for you"),
    ],
)
def test_a_bad_profile_list_is_refused(
    write_recipe: RecipeWriter, profiles: object, match: str
) -> None:
    with pytest.raises(RecipeError, match=rf"dosbox_profiles: .*{match}"):
        _ = recipe.load(write_recipe(dosbox_profiles=profiles))


def test_a_literal_dosbox_conf_block_loads(write_recipe: RecipeWriter) -> None:
    text = (
        "id: demo\nname: Demo\nsummary: S\nrun:\n  exec: D.EXE\n"
        + "dosbox_conf: |\n  [cpu]\n  cpu_cycles = 20000\n"
    )

    assert recipe.load(write_recipe(text)).dosbox_conf == "[cpu]\ncpu_cycles = 20000"


def test_a_folded_dosbox_conf_is_refused(write_recipe: RecipeWriter) -> None:
    text = (
        "id: demo\nname: Demo\nsummary: S\nrun:\n  exec: D.EXE\n"
        + "dosbox_conf: >\n  [cpu]\n  cpu_cycles = 20000\n"
    )

    with pytest.raises(RecipeError, match=r"dosbox_conf: is one line"):
        _ = recipe.load(write_recipe(text))


def test_a_dosbox_conf_that_is_not_text_is_refused(write_recipe: RecipeWriter) -> None:
    with pytest.raises(RecipeError, match=r"dosbox_conf: must be a block of DOSBox"):
        _ = recipe.load(write_recipe(dosbox_conf=["cpu"]))


def test_every_drafted_placeholder_is_named_at_once(write_recipe: RecipeWriter) -> None:
    path = write_recipe(
        id="TODO",
        name="TODO",
        summary=" TODO ",
        media={"type": "disc", "image": "TODO"},
        install={"exec": "TODO", "marker": "TODO"},
        run={"exec": "TODO"},
    )

    with pytest.raises(RecipeError) as raised:
        _ = recipe.load(path)

    assert str(raised.value) == (
        f"{path}: id, name, summary, media.image, install.exec, install.marker, "
        + "run.exec: still a drafted TODO; fill these in from the game itself"
    )


def test_a_drafted_placeholder_is_refused_in_every_text_field(
    write_recipe: RecipeWriter,
) -> None:
    path = write_recipe(
        version="TODO",
        longname="TODO",
        developer="TODO",
        publisher="TODO",
        genre="TODO",
        icon="TODO",
        license="TODO",
        homepage="TODO",
        description="TODO",
        source={"hint": "TODO"},
        media={"type": "disc", "image": "TODO", "root": "TODO"},
        install={"exec": "SETUP.EXE", "marker": "GAME.EXE"},
        run={"exec": "GAME.EXE", "workdir": "TODO"},
        setup={"exec": "TODO", "workdir": "TODO"},
        dosbox_conf="TODO",
        provenance={"media": "TODO"},
    )

    with pytest.raises(RecipeError) as raised:
        _ = recipe.load(path)

    assert str(raised.value) == (
        f"{path}: version, longname, developer, publisher, genre, icon, license, "
        + "homepage, description, source.hint, media.image, media.root, "
        + "run.workdir, setup.exec, setup.workdir, dosbox_conf, provenance.media: "
        + "still a drafted TODO; fill these in from the game itself"
    )


def test_a_finished_recipe_is_not_taken_for_a_draft(write_recipe: RecipeWriter) -> None:
    assert recipe.load(write_recipe(name="TODO list")).name == "TODO list"


def recipe_text_for(game_id: str) -> str:
    return f"id: {game_id}\nname: N\nsummary: S\nrun:\n  exec: G.EXE\n"


def put(directory: Path, folder: str, text: str | None = None) -> Path:
    """Write `<directory>/<folder>/recipe.yaml`, by default holding that id."""
    path = directory / folder / "recipe.yaml"
    path.parent.mkdir(parents=True)
    _ = path.write_text(text or recipe_text_for(folder), encoding="utf-8")
    return path


@pytest.fixture
def shelf(tmp_path: Path) -> Path:
    """An empty recipe directory."""
    directory = tmp_path / "recipes"
    directory.mkdir()
    return directory


def test_find_takes_a_recipe_file_as_given(write_recipe: RecipeWriter) -> None:
    path = write_recipe()

    assert recipe.find(str(path), []) == path


def test_find_takes_a_recipe_folder_as_given(write_recipe: RecipeWriter) -> None:
    path = write_recipe()

    assert recipe.find(str(path.parent), []) == path.parent / "recipe.yaml"
    assert recipe.load(recipe.find(str(path.parent), [])).id == "demo"


def test_find_looks_a_name_up_as_a_folder_in_each_directory_in_turn(
    tmp_path: Path,
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    for directory in (first, second):
        _ = put(directory, "dune")
    _ = put(second, "dune2")

    assert recipe.find("dune", [first, second]) == first / "dune" / "recipe.yaml"
    assert recipe.find("dune2", [first, second]) == second / "dune2" / "recipe.yaml"


@pytest.mark.parametrize(
    "layout", ["dune.yaml", "dune.yml", "dune/recipe.yml", "dune/dune.yaml"]
)
def test_find_takes_a_name_only_as_a_folder_holding_recipe_yaml(
    tmp_path: Path, layout: str
) -> None:
    path = tmp_path / layout
    path.parent.mkdir(exist_ok=True)
    _ = path.write_text(recipe_text_for("dune"), encoding="utf-8")

    with pytest.raises(RecipeError, match="no recipe 'dune'"):
        _ = recipe.find("dune", [tmp_path])


@pytest.mark.parametrize("folder", ["mine", "dune2.bak"])
def test_a_recipe_whose_folder_is_not_named_after_its_id_is_refused(
    tmp_path: Path, folder: str
) -> None:
    path = put(tmp_path, folder, recipe_text_for("dune2"))

    with pytest.raises(RecipeError) as raised:
        _ = recipe.load(path)

    assert str(raised.value) == (
        f"{path}: id: folder {folder} holds id 'dune2'; name the folder dune2"
    )


@pytest.mark.parametrize("name", ["dune2.yaml", "recipe.yml", "dune2"])
def test_a_recipe_file_not_named_recipe_yaml_is_refused(
    tmp_path: Path, name: str
) -> None:
    path = tmp_path / "dune2" / name
    path.parent.mkdir()
    _ = path.write_text(recipe_text_for("dune2"), encoding="utf-8")

    with pytest.raises(RecipeError) as raised:
        _ = recipe.load(path)

    assert str(raised.value) == (
        f"{path}: a recipe is a folder named after its id; "
        + "save this file as dune2/recipe.yaml"
    )


def test_a_recipe_found_by_a_relative_path_is_named_by_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = put(tmp_path, "dune2")
    monkeypatch.chdir(tmp_path / "dune2")

    assert recipe.load(recipe.find(".", [])).id == "dune2"
    assert recipe.load(recipe.find("recipe.yaml", [])).id == "dune2"


def test_find_by_name_finds_what_load_all_lists_by_id(shelf: Path) -> None:
    for game_id in ("dune2", "lemmings"):
        _ = put(shelf, game_id)
    mine = put(shelf, "mine", recipe_text_for("other"))

    loaded, problems = recipe.load_all(shelf)

    assert [r.id for r in loaded] == ["dune2", "lemmings"]
    assert problems == [
        f"{mine}: id: folder mine holds id 'other'; name the folder other"
    ]
    for listed in loaded:
        assert recipe.load(recipe.find(listed.id, [shelf])) == listed


def test_find_says_where_it_looked(tmp_path: Path) -> None:
    with pytest.raises(
        RecipeError, match=rf"no recipe 'x' \(looked in: {re.escape(str(tmp_path))}\)"
    ):
        _ = recipe.find("x", [tmp_path])


def test_load_all_keeps_going_past_a_bad_recipe(shelf: Path) -> None:
    _ = put(shelf, "good")
    _ = put(shelf, "other")
    bad = put(shelf, "bad", "id: bad\n")

    loaded, problems = recipe.load_all(shelf)

    assert [r.id for r in loaded] == ["good", "other"]
    assert len(problems) == 1
    assert problems[0].startswith(f"{bad}: name: is required")


def test_load_all_reports_a_folder_without_a_recipe_and_a_loose_yaml_file(
    shelf: Path,
) -> None:
    _ = put(shelf, "good")
    (shelf / "empty").mkdir()
    for name in ("loose.yaml", "loose.yml"):
        _ = (shelf / name).write_text(recipe_text_for("loose"), encoding="utf-8")
    _ = (shelf / "README.md").write_text("notes\n", encoding="utf-8")

    loaded, problems = recipe.load_all(shelf)

    assert [r.id for r in loaded] == ["good"]
    assert problems == [
        f"{shelf / 'empty'}: no recipe.yaml in this folder",
        f"{shelf / 'loose.yaml'}: recipes are folders: save it as <id>/recipe.yaml",
        f"{shelf / 'loose.yml'}: recipes are folders: save it as <id>/recipe.yaml",
    ]


def test_an_error_names_the_file_by_its_whole_path(write_recipe: RecipeWriter) -> None:
    path = write_recipe(run=None)

    with pytest.raises(RecipeError) as raised:
        _ = recipe.load(path)

    assert str(raised.value).startswith(f"{Path(path)}: ")
    assert path.is_absolute()


def test_an_impossible_date_is_invalid_yaml(write_recipe: RecipeWriter) -> None:
    text = (
        "id: demo\nname: Demo\nsummary: S\nrun:\n  exec: D.EXE\n"
        + "provenance:\n  date: 2026-02-30\n"
    )
    path = write_recipe(text)

    with pytest.raises(RecipeError, match=rf"^{re.escape(str(path))}: invalid YAML"):
        _ = recipe.load(path)


def test_load_all_skips_a_recipe_with_an_impossible_date(shelf: Path) -> None:
    _ = put(shelf, "good")
    bad = put(shelf, "bad", "year: 1992\ndate: 2026-02-30\n")

    loaded, problems = recipe.load_all(shelf)

    assert [r.id for r in loaded] == ["good"]
    assert len(problems) == 1
    assert problems[0].startswith(f"{bad}: invalid YAML")
