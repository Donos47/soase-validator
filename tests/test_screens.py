"""Tests of per-file screen Definitions and the bundled ``.window`` Definitions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.definition_helpers import count_nodes, fields, provenance, render_screen, sample_value

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.model import Diagnostic, Severity
from soase_validator.engine.parser import parse
from soase_validator.engine.registry import (
    BlockDef,
    FieldDef,
    Registry,
    StructureDef,
    load_registry,
    load_registry_from_texts,
    structure_to_json,
)
from soase_validator.engine.validator import ValidationContext, definition_warnings, validate
from soase_validator.engine.versions import GameVersion

_SIZE = {"node": "field", "name": "size", "validation": "Position", "constraint": "count=2"}
_TIP = {"node": "field", "name": "tip", "validation": "String", "required": True}
_AREA = {"node": "field", "name": "area", "validation": "Position", "constraint": "count=4"}
_BOX = {
    "node": "block",
    "name": "box",
    "required": True,
    "children": [
        dict(_AREA, required=True),
        {"node": "field", "name": "gap", "validation": "Integer"},
    ],
}


def _demo_registry() -> Registry:
    """Build a registry with one small screen named Demo."""
    demo = {
        "name": "Window.Demo",
        "extension": ".window",
        "screen": "demo",
        "children": [dict(_SIZE, required=True), _TIP, _BOX],
    }
    return load_registry_from_texts({"w.json": json.dumps({"structures": [demo]})})


def _check(
    text: str, name: str = "Demo.window", registry: Registry | None = None
) -> list[Diagnostic]:
    """Parse and validate text as the named file."""
    path = Path(name)
    parsed = parse(text, path)
    context = ValidationContext(registry or _demo_registry(), GameVersion.REBELLION_198, path)
    return validate(parsed, context)


_GOOD = 'TXT\nsize [10, 20]\ntip "a"\nbox\n\tarea [0, 1, 2, 3]\n\tgap 4\n'


def test_screen_file_that_matches_its_definition_has_no_diagnostics() -> None:
    assert _check(_GOOD) == []


def test_screen_is_selected_by_file_name_ignoring_case() -> None:
    assert _check(_GOOD, "DEMO.window") == []
    assert _check(_GOOD, "demo.WINDOW") == []


def test_file_name_without_a_screen_definition_is_a_warning() -> None:
    found = _check(_GOOD, "Other.window")
    assert [(d.code, d.severity) for d in found] == [(dg.V09.code, dg.V09.severity)]
    assert found[0].range.start.line == 0
    assert "Other.window" in found[0].message


def test_extension_without_screens_is_not_validated() -> None:
    assert _check(_GOOD, "Other.window", registry=load_registry_from_texts({})) == []


def test_unknown_key_is_an_error() -> None:
    found = _check(_GOOD + "extra 1\n")
    assert [(d.code, d.severity) for d in found] == [(dg.V02.code, Severity.ERROR)]


def test_unknown_block_is_reported_once_and_not_entered() -> None:
    found = _check(_GOOD + "ghost\n\tarea [0]\n\tother 1\n")
    assert [d.code for d in found] == [dg.V02.code]
    assert "ghost" in found[0].message


def test_key_at_another_header_path_is_an_error_naming_its_path() -> None:
    nested = _GOOD.replace("\tgap 4\n", '\tgap 4\n\ttip "b"\n')
    found = _check(nested)
    assert [(d.code, d.severity) for d in found] == [(dg.V02.code, Severity.ERROR)]
    assert "the top level" in found[0].message
    one_level_up = _GOOD.replace("\tgap 4\n", "gap 4\n")
    found = _check(one_level_up)
    assert [d.code for d in found] == [dg.V02.code]
    assert "box" in found[0].message


def test_omitted_key_is_a_warning_on_its_block() -> None:
    top = _check(_GOOD.replace('tip "a"\n', ""))
    assert [(d.code, d.severity, d.range.start.line) for d in top] == [
        (dg.V04.code, Severity.WARNING, 0)
    ]
    inner = _check(_GOOD.replace("\tarea [0, 1, 2, 3]\n", ""))
    assert [(d.code, d.severity, d.range.start.line) for d in inner] == [
        (dg.V04.code, Severity.WARNING, 3)
    ]


def test_omitted_block_is_a_warning() -> None:
    found = _check('TXT\nsize [10, 20]\ntip "a"\n')
    assert [(d.code, d.severity) for d in found] == [(dg.V04.code, Severity.WARNING)]
    assert "box" in found[0].message


def test_optional_key_may_be_omitted() -> None:
    assert _check(_GOOD.replace("\tgap 4\n", "")) == []


@pytest.mark.parametrize(
    "bad",
    [
        _GOOD.replace("[10, 20]", "[10, 20, 30]"),
        _GOOD.replace("[10, 20]", "[10.5, 20]"),
        _GOOD.replace('tip "a"', "tip 5"),
        _GOOD.replace('tip "a"', 'tip "a'),
        _GOOD.replace("gap 4", "gap TRUE"),
        _GOOD.replace("box\n", 'box "x"\n'),
        _GOOD.replace('tip "a"', "tip\n\tsub 1"),
        _GOOD.replace("gap 4", "gap"),
    ],
)
def test_wrong_value_shape_is_an_error(bad: str) -> None:
    found = [d for d in _check(bad) if d.code not in {dg.P05.code, dg.V04.code}]
    assert found
    assert {d.code for d in found} <= {dg.V05.code, dg.V02.code}
    assert dg.V05.code in {d.code for d in found}


def test_repeated_keys_and_any_order_are_accepted() -> None:
    reordered = 'TXT\ntip "a"\ntip "b"\nbox\n\tgap 4\n\tarea [0, 1, 2, 3]\nsize [1, 2]\n'
    assert _check(reordered) == []


def test_archive_version_of_a_txt2_file_is_accepted() -> None:
    assert _check("TXT2\nSinsArchiveVersion 193\n" + _GOOD.removeprefix("TXT\n")) == []


def test_keyless_row_is_an_error() -> None:
    found = _check(_GOOD + "[ 1, 2 ]\n")
    assert [d.code for d in found] == [dg.V02.code]


def test_screen_without_extension_is_a_load_warning() -> None:
    bad = {"name": "S", "screen": "demo", "children": []}
    registry = load_registry_from_texts({"w.json": json.dumps({"structures": [bad]})})
    assert [w.code for w in registry.warnings] == [dg.D01.code]
    assert registry.structure("S") is None


def test_two_structures_for_one_screen_are_a_load_warning() -> None:
    first = {"name": "A", "extension": ".window", "screen": "demo", "children": []}
    second = {"name": "B", "extension": ".window", "screen": "DEMO", "children": []}
    registry = load_registry_from_texts({"w.json": json.dumps({"structures": [first, second]})})
    assert [w.code for w in registry.warnings] == [dg.D01.code]
    assert registry.structure_for_screen(".window", "demo") is registry.structure("A")


def test_screen_structures_are_not_the_root_of_their_extension() -> None:
    registry = _demo_registry()
    assert registry.structure_for_extension(".window") is None
    assert registry.has_screens("window") and registry.has_screens(".WINDOW")
    assert not registry.has_screens(".galaxy")
    assert registry.structure_for_screen("window", "Demo") is registry.structure("Window.Demo")


def test_block_node_round_trips_through_json() -> None:
    structure = _demo_registry().structure("Window.Demo")
    assert structure is not None
    again = load_registry_from_texts(
        {"w.json": json.dumps({"structures": [structure_to_json(structure)]})}
    )
    assert again.warnings == ()
    assert again.structure("Window.Demo") == structure


def _screens(registry: Registry) -> list[StructureDef]:
    structures = [registry.structure(name) for name in registry.structure_names]
    return [s for s in structures if s is not None and s.screen]


def test_bundled_window_definitions_load_cleanly() -> None:
    registry = load_registry()
    assert registry.warnings == ()
    assert definition_warnings(registry) == ()
    assert registry.has_screens(".window")
    assert registry.structure_for_extension(".window") is None


def test_bundled_window_definitions_match_their_provenance() -> None:
    registry = load_registry()
    (entry,) = [e for e in provenance()["handwritten_definitions"] if e["file"] == "window.json"]
    screens = _screens(registry)
    assert len(screens) == len(entry["verify"])
    for check in entry["verify"]:
        structure = registry.structure(check["structure"])
        assert structure is not None, check
        assert registry.structure_for_screen(".window", check["screen"]) is structure
        assert structure.extension == ".window"
        assert count_nodes(structure.children) == check["nodes"], check
    shapes = entry["keys"]
    optional = {(e["screen"], key) for e in entry["added_screens"] for key in e["optional_keys"]}
    for structure in screens:
        for field in fields(structure.children):
            expected = field.validation + (f" {field.constraint}" if field.constraint else "")
            recorded = shapes[field.name].split(";")[0].split(" / ")
            assert expected in recorded, (structure.name, field.name)
            assert field.required or (structure.screen, field.name) in optional, (
                structure.name,
                field.name,
            )


def test_every_bundled_screen_accepts_a_file_written_from_its_definition() -> None:
    registry = load_registry()
    for structure in _screens(registry):
        text = "TXT\n" + "\n".join(render_screen(structure.children, 0)) + "\n"
        name = f"{structure.screen}.window"
        assert _check(text, name, registry) == [], structure.name


def test_every_bundled_screen_rejects_a_key_moved_to_another_header_path() -> None:
    registry = load_registry()
    checked = 0
    for structure in _screens(registry):
        blocks = [n for n in structure.children if isinstance(n, BlockDef)]
        fields = [n for n in structure.children if isinstance(n, FieldDef)]
        if not (blocks and fields):
            continue
        block, top = blocks[0], fields[0]
        if top.name in {n.name for n in block.children}:
            continue
        lines = render_screen(structure.children, 0)
        header = lines.index(block.name)
        moved = [*lines[: header + 1], f"\t{top.name} {sample_value(top)}", *lines[header + 1 :]]
        found = _check("TXT\n" + "\n".join(moved) + "\n", f"{structure.screen}.window", registry)
        assert [d.code for d in found] == [dg.V02.code], structure.name
        assert found[0].severity is Severity.ERROR
        checked += 1
    assert checked


_STEAM_OPTIONAL = (
    "hasUpdateButton",
    "privacyPolicyButton",
    "privacyPolicyCommandLine",
    "gdprDialog",
    "textEntryDef",
)


def _steam_lines(omit: tuple[str, ...]) -> list[str]:
    registry = load_registry()
    structure = registry.structure_for_screen(".window", "steammainmenuscreen")
    assert structure is not None
    lines = render_screen(structure.children, 0)
    kept: list[str] = []
    skipping = False
    for line in lines:
        key = line.split(" ", 1)[0]
        if not line.startswith("\t"):
            skipping = key in omit
        if not skipping:
            kept.append(line)
    return kept


def test_steam_main_menu_screen_does_not_require_its_optional_keys() -> None:
    registry = load_registry()
    text = "TXT\n" + "\n".join(_steam_lines(_STEAM_OPTIONAL)) + "\n"
    assert _check(text, "SteamMainMenuScreen.window", registry) == []


def test_steam_main_menu_screen_still_requires_the_other_keys() -> None:
    registry = load_registry()
    text = "TXT\n" + "\n".join(_steam_lines(("backdrop",))) + "\n"
    found = _check(text, "SteamMainMenuScreen.window", registry)
    assert [d.code for d in found] == [dg.V04.code]
