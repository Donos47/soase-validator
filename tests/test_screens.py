"""Tests of per-file screen Definitions and the bundled ``.window`` Definitions."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Severity
from soase_validator.engine.parser import parse
from soase_validator.engine.primitives import NumericPrefs, check_string
from soase_validator.engine.references import REFERENCE_KINDS
from soase_validator.engine.registry import (
    BlockDef,
    FieldDef,
    Node,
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


def test_string_primitive_accepts_only_terminated_quoted_strings() -> None:
    def value(text: str) -> Any:
        return parse(f"k {text}\n").nodes[0].value

    prefs = NumericPrefs()
    assert check_string(value('"abc"'), prefs).ok
    assert check_string(value('""'), prefs).ok
    assert not check_string(value('"abc'), prefs).ok
    for text in ("1", "TRUE", "[ 1, 2 ]", "ffffffff"):
        assert not check_string(value(text), prefs).ok


def _screens(registry: Registry) -> list[StructureDef]:
    structures = [registry.structure(name) for name in registry.structure_names]
    return [s for s in structures if s is not None and s.screen]


def _count(nodes: tuple[Node, ...]) -> int:
    return sum(1 + (_count(n.children) if isinstance(n, BlockDef) else 0) for n in nodes)


def _fields(nodes: tuple[Node, ...]) -> list[FieldDef]:
    found: list[FieldDef] = []
    for node in nodes:
        if isinstance(node, BlockDef):
            found.extend(_fields(node.children))
        elif isinstance(node, FieldDef):
            found.append(node)
    return found


def _provenance() -> dict[str, Any]:
    text = resources.files("soase_validator.definitions").joinpath("PROVENANCE.json")
    return json.loads(text.read_text("utf-8"))


_SAMPLES = {
    "String": '"x"',
    "Integer": "1",
    "Decimal": "0.500000",
    "Boolean": "TRUE",
    "Color": "ff00ff00",
}


def _sample(field: FieldDef) -> str:
    if field.validation == "Position":
        count = int((field.constraint or "count=2").removeprefix("count="))
        return "[" + ", ".join(["1"] * count) + "]"
    if field.validation in REFERENCE_KINDS:
        return '""'
    return _SAMPLES[field.validation or ""]


def _render(nodes: tuple[Node, ...], depth: int) -> list[str]:
    lines: list[str] = []
    for node in nodes:
        pad = "\t" * depth
        if isinstance(node, BlockDef):
            lines.append(f"{pad}{node.name}")
            lines.extend(_render(node.children, depth + 1))
        elif isinstance(node, FieldDef):
            lines.append(f"{pad}{node.name} {_sample(node)}")
    return lines


def test_bundled_window_definitions_load_cleanly() -> None:
    registry = load_registry()
    assert registry.warnings == ()
    assert definition_warnings(registry) == ()
    assert registry.has_screens(".window")
    assert registry.structure_for_extension(".window") is None


def test_bundled_window_definitions_match_their_provenance() -> None:
    registry = load_registry()
    (entry,) = [e for e in _provenance()["handwritten_definitions"] if e["file"] == "window.json"]
    screens = _screens(registry)
    assert len(screens) == len(entry["verify"])
    for check in entry["verify"]:
        structure = registry.structure(check["structure"])
        assert structure is not None, check
        assert registry.structure_for_screen(".window", check["screen"]) is structure
        assert structure.extension == ".window"
        assert _count(structure.children) == check["nodes"], check
    shapes = entry["keys"]
    optional = {(e["screen"], key) for e in entry["added_screens"] for key in e["optional_keys"]}
    for structure in screens:
        for field in _fields(structure.children):
            expected = field.validation + (f" {field.constraint}" if field.constraint else "")
            recorded = shapes[field.name].split(";")[0].split(" / ")
            assert expected in recorded, (structure.name, field.name)
            assert field.required or (structure.screen, field.name) in optional, (
                structure.name,
                field.name,
            )


def test_bundled_window_definitions_use_known_value_types() -> None:
    known = {*_SAMPLES, "Position", *REFERENCE_KINDS}
    for structure in _screens(load_registry()):
        assert {f.validation for f in _fields(structure.children)} <= known, structure.name


def test_every_bundled_screen_accepts_a_file_written_from_its_definition() -> None:
    registry = load_registry()
    for structure in _screens(registry):
        text = "TXT\n" + "\n".join(_render(structure.children, 0)) + "\n"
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
        lines = _render(structure.children, 0)
        header = lines.index(block.name)
        moved = [*lines[: header + 1], f"\t{top.name} {_sample(top)}", *lines[header + 1 :]]
        found = _check("TXT\n" + "\n".join(moved) + "\n", f"{structure.screen}.window", registry)
        assert [d.code for d in found] == [dg.V02.code], structure.name
        assert found[0].severity is Severity.ERROR
        checked += 1
    assert checked


def test_bundled_window_file_name_without_a_definition_is_an_error() -> None:
    found = _check("TXT\n", "NoSuchScreen.window", load_registry())
    assert [d.code for d in found] == [dg.V09.code]


def test_facade_validates_window_files_by_name(tmp_path: Path) -> None:
    engine = Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
        registry=_demo_registry(),
    )
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    good = tmp_path / "Demo.window"
    good.write_text(_GOOD, encoding="utf-8", newline="\n")
    other = tmp_path / "Other.window"
    other.write_text(_GOOD, encoding="utf-8", newline="\n")
    assert engine.validate_file(good) == []
    assert [d.code for d in engine.validate_file(other)] == [dg.V09.code]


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
    lines = _render(structure.children, 0)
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
