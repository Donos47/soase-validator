"""Tests of declared reference fields inside screen and block Definitions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic
from soase_validator.engine.parser import parse
from soase_validator.engine.primitives import NumericPrefs
from soase_validator.engine.references import (
    Found,
    NotFound,
    ReferenceLookup,
    ResolveResult,
    Unknown,
)
from soase_validator.engine.registry import Registry, load_registry_from_texts
from soase_validator.engine.screens import validate_blocks, validate_screen
from soase_validator.engine.validator import ValidationContext, validate
from soase_validator.engine.versions import GameVersion

_BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "{name}"\n'
_NAME = {"node": "field", "name": "name", "validation": "String"}
_BRUSH = {"node": "field", "name": "brush", "validation": "Brush"}
_BOX = {"node": "block", "name": "box", "children": [_BRUSH]}


class _Lookup:
    """Lookup that returns one fixed result and records the calls."""

    def __init__(self, result: ResolveResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str, str]] = []

    def resolve(self, kind: str, name: str, file_extension: str = "") -> ResolveResult:
        self.calls.append((kind, name, file_extension))
        return self.result


def _registry() -> Registry:
    """Build a registry with a screen and a block Definition that declare references."""
    structures = [
        {
            "name": "Window.Demo",
            "extension": ".window",
            "screen": "demo",
            "children": [_NAME, _BRUSH, _BOX],
        },
        {"name": "Blocks", "extension": ".blk", "children": [_NAME, _BRUSH, _BOX]},
        {
            "name": "Window.Plain",
            "extension": ".window",
            "screen": "plain",
            "children": [_NAME, dict(_BOX, children=[_NAME])],
        },
    ]
    return load_registry_from_texts({"s.json": json.dumps({"structures": structures})})


def _screen(text: str, lookup: ReferenceLookup, name: str = "Demo.window") -> list[Diagnostic]:
    path = Path(name)
    return validate_screen(parse(text, path), _registry(), path, NumericPrefs(), lookup)


def _blocks(text: str, lookup: ReferenceLookup) -> list[Diagnostic]:
    path = Path("a.blk")
    root = _registry().structure_for_extension(".blk")
    assert root is not None
    return validate_blocks(parse(text, path), root, path, NumericPrefs(), lookup)


def _codes(found: list[Diagnostic]) -> list[str]:
    return [d.code for d in found]


@pytest.mark.parametrize("name", ["Demo.window", "a.blk"])
def test_resolved_name_gives_nothing(name: str) -> None:
    lookup = _Lookup(Found())
    text = 'TXT\nbrush "Known"\nbox\n\tbrush "Known"\n'
    found = _screen(text, lookup) if name.endswith(".window") else _blocks(text, lookup)
    assert found == []
    assert [call[:2] for call in lookup.calls] == [("Brush", "Known"), ("Brush", "Known")]


@pytest.mark.parametrize("name", ["Demo.window", "a.blk"])
def test_unresolved_name_gives_the_entity_file_diagnostic(name: str) -> None:
    lookup = _Lookup(NotFound())
    text = 'TXT\nbrush "Gone"\nbox\n\tbrush "Gone"\n'
    found = _screen(text, lookup) if name.endswith(".window") else _blocks(text, lookup)
    assert _codes(found) == [dg.R01.code, dg.R01.code]
    assert found[0].severity == dg.CODE_CATALOGUE[dg.R01.code].severity
    assert found[0].message == "Unresolved Brush reference 'Gone'"
    assert (found[0].range.start.line, found[1].range.start.line) == (1, 3)
    assert lookup.calls[0][2] == (".window" if name.endswith(".window") else ".blk")


def test_empty_value_is_not_reported_or_looked_up() -> None:
    lookup = _Lookup(NotFound())
    assert _screen('TXT\nbrush ""\n', lookup) == []
    assert _blocks('TXT\nbrush ""\n', lookup) == []
    assert lookup.calls == []


def test_incomplete_chain_reports_nothing() -> None:
    assert _screen('TXT\nbrush "Gone"\n', _Lookup(Unknown())) == []
    assert _blocks('TXT\nbrush "Gone"\n', _Lookup(Unknown())) == []


def test_unquoted_reference_value_is_a_value_error() -> None:
    assert _codes(_screen("TXT\nbrush 5\n", _Lookup(NotFound()))) == [dg.V05.code]


def test_default_lookup_reports_no_unresolved_reference() -> None:
    path = Path("Demo.window")
    parsed = parse('TXT\nbrush "Gone"\n', path)
    assert validate_screen(parsed, _registry(), path, NumericPrefs()) == []


def test_validate_passes_the_context_lookup_to_both_routes() -> None:
    lookup = _Lookup(NotFound())
    for name in ("Demo.window", "a.blk"):
        path = Path(name)
        context = ValidationContext(_registry(), GameVersion.REBELLION_198, path, lookup=lookup)
        assert _codes(validate(parse('TXT\nbrush "Gone"\n', path), context)) == [dg.R01.code]


def test_screen_without_reference_fields_never_asks_the_lookup() -> None:
    lookup = _Lookup(NotFound())
    found = _screen('TXT\nname "x"\nbox\n\tname "y"\n', lookup, "Plain.window")
    assert found == []
    assert lookup.calls == []


def _engine(tmp_path: Path) -> Engine:
    return Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
        registry=_registry(),
    )


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_engine_reports_unresolved_reference_and_revalidates_on_referenced_file_change(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "parent"
    project = tmp_path / "project"
    _write(parent, "Window/p.brushes", _BRUSHES.format(name="ParentBrush"))
    _write(project, "soase.json", json.dumps({"layers": ["../parent"]}))
    good = _write(project, "Demo.window", 'TXT\nbrush "parentbrush"\n')
    block = _write(project, "a.blk", 'TXT\nbox\n\tbrush "LaterBrush"\n')
    engine = _engine(tmp_path)

    assert engine.validate_file(good) == []
    found = engine.validate_file(block)
    assert _codes(found) == [dg.R01.code]
    assert "LaterBrush" in found[0].message

    added = _write(parent, "Window/new.brushes", _BRUSHES.format(name="LaterBrush"))
    assert engine.on_file_saved(added) == {block}
    assert engine.validate_file(block) == []

    added.unlink()
    assert engine.on_file_saved(added) == {block}
    assert _codes(engine.validate_file(block)) == [dg.R01.code]


def test_engine_screen_file_is_a_dependent_of_the_names_it_resolved(tmp_path: Path) -> None:
    parent = tmp_path / "parent"
    project = tmp_path / "project"
    _write(parent, "Window/p.brushes", _BRUSHES.format(name="ParentBrush"))
    _write(project, "soase.json", json.dumps({"layers": ["../parent"]}))
    window = _write(project, "Demo.window", 'TXT\nbrush "NewBrush"\n')
    engine = _engine(tmp_path)

    assert _codes(engine.validate_file(window)) == [dg.R01.code]
    added = _write(parent, "Window/new.brushes", _BRUSHES.format(name="NewBrush"))
    assert engine.on_file_saved(added) == {window}
    assert engine.validate_file(window) == []


def test_engine_incomplete_chain_reports_no_unresolved_reference(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(project, "soase.json", json.dumps({"layers": ["../missing"]}))
    window = _write(project, "Demo.window", 'TXT\nbrush "Gone"\n')
    found = _engine(tmp_path).validate_file(window)
    assert dg.R01.code not in _codes(found)
