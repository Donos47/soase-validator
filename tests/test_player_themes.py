"""Tests of the bundled ``.playerthemes`` Definition."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.definition_helpers import count_nodes, fields, provenance

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.model import Diagnostic, Severity
from soase_validator.engine.parser import parse
from soase_validator.engine.registry import BlockDef, load_registry
from soase_validator.engine.validator import ValidationContext, definition_warnings, validate
from soase_validator.engine.versions import GameVersion

_BLOCKS = ("Icon", "IconOverlay", "Picture", "PlanetIcon")
_BLOCK_BODY = (
    '\ttextureName "tex"\n'
    "\tstartTopLeft [0,1]\n"
    "\twidth 4\n"
    "\theight 5\n"
    "\trowItemCount 6\n"
    "\thorizontalStride 7\n"
    "\tverticalStride 8\n"
)
_GOOD = "TXT\nthemeCount 3\n" + "".join(f"{name}\n{_BLOCK_BODY}" for name in _BLOCKS)


def _check(text: str, name: str = "Some.playerThemes") -> list[Diagnostic]:
    """Parse and validate text as the named file against the bundled Definitions."""
    path = Path(name)
    context = ValidationContext(load_registry(), GameVersion.REBELLION_198, path)
    return validate(parse(text, path), context)


def _summary(found: list[Diagnostic]) -> list[tuple[str, Severity]]:
    return [(d.code, d.severity) for d in found]


def test_definition_loads_without_warnings_and_is_the_root_of_its_extension() -> None:
    registry = load_registry()
    assert registry.warnings == ()
    assert definition_warnings(registry) == ()
    structure = registry.structure("PlayerThemes")
    assert structure is not None
    assert structure.screen is None
    assert registry.structure_for_extension(".playerthemes") is structure
    assert registry.structure_for_extension(".playerThemes") is structure
    assert not registry.has_screens(".playerthemes")


def test_definition_matches_its_provenance() -> None:
    (entry,) = [
        e for e in provenance()["handwritten_definitions"] if e["file"] == "player_themes.json"
    ]
    (check,) = entry["verify"]
    structure = load_registry().structure(check["structure"])
    assert structure is not None
    assert structure.extension == check["extension"]
    assert count_nodes(structure.children) == check["nodes"]
    for field in fields(structure.children):
        expected = field.validation + (f" {field.constraint}" if field.constraint else "")
        assert entry["keys"][field.name].split(";")[0] == expected, field.name
        assert field.required, field.name
    blocks = {n.name for n in structure.children if isinstance(n, BlockDef)}
    assert blocks == set(_BLOCKS)
    assert all(entry["keys"][name] == "block at the top level" for name in blocks)


@pytest.mark.parametrize("name", ["X.playerThemes", "X.playerthemes", "X.PLAYERTHEMES"])
def test_extension_is_matched_ignoring_case(name: str) -> None:
    assert _check(_GOOD, name) == []
    assert _summary(_check(_GOOD + "extra 1\n", name)) == [(dg.V02.code, Severity.ERROR)]


def test_file_name_does_not_select_the_definition() -> None:
    assert _check(_GOOD, "AnythingAtAll.playerThemes") == []


def test_real_shaped_file_is_accepted() -> None:
    spaced = _GOOD.replace("[0,1]", "[0 , 1]").replace("themeCount 3", "themeCount 40")
    reordered = "TXT\n" + "".join(f"{n}\n{_BLOCK_BODY}" for n in reversed(_BLOCKS))
    assert _check(spaced) == []
    assert _check(reordered + "themeCount 3\n") == []


def test_theme_count_is_not_limited() -> None:
    assert _check(_GOOD.replace("themeCount 3", "themeCount 0")) == []
    assert _check(_GOOD.replace("themeCount 3", "themeCount 100000")) == []


def test_omitted_top_level_key_is_a_warning_on_the_header() -> None:
    found = _check(_GOOD.replace("themeCount 3\n", ""))
    assert [(d.code, d.severity, d.range.start.line) for d in found] == [
        (dg.V04.code, Severity.WARNING, 0)
    ]
    assert "themeCount" in found[0].message


def test_omitted_block_is_a_warning() -> None:
    found = _check(_GOOD.replace(f"Picture\n{_BLOCK_BODY}", ""))
    assert _summary(found) == [(dg.V04.code, Severity.WARNING)]
    assert "Picture" in found[0].message


def test_omitted_child_key_is_a_warning_on_its_block() -> None:
    found = _check(_GOOD.replace("\theight 5\n", "", 1))
    assert [(d.code, d.severity, d.range.start.line) for d in found] == [
        (dg.V04.code, Severity.WARNING, 2)
    ]
    assert "height" in found[0].message


def test_unknown_key_is_an_error() -> None:
    assert _summary(_check(_GOOD + "extra 1\n")) == [(dg.V02.code, Severity.ERROR)]
    inner = _GOOD.replace("\theight 5\n", "\theight 5\n\textra 1\n", 1)
    assert _summary(_check(inner)) == [(dg.V02.code, Severity.ERROR)]


def test_key_at_another_header_path_is_an_error_naming_its_path() -> None:
    top = _check(_GOOD + "width 4\n")
    assert _summary(top) == [(dg.V02.code, Severity.ERROR)]
    assert "Icon" in top[0].message
    inner = _check(_GOOD.replace("\twidth 4\n", "\twidth 4\n\tthemeCount 3\n", 1))
    assert _summary(inner) == [(dg.V02.code, Severity.ERROR)]
    assert "the top level" in inner[0].message
    nested = _check(_GOOD.replace("\twidth 4\n", "\twidth 4\n\tPicture\n", 1))
    assert dg.V02.code in {d.code for d in nested}


@pytest.mark.parametrize(
    "bad",
    [
        _GOOD.replace("themeCount 3", 'themeCount "3"'),
        _GOOD.replace("themeCount 3", "themeCount [1,2]"),
        _GOOD.replace('textureName "tex"', "textureName 5"),
        _GOOD.replace("[0,1]", "[0,1,2]"),
        _GOOD.replace("[0,1]", "[0]"),
        _GOOD.replace("[0,1]", "[0.5,1]"),
        _GOOD.replace("[0,1]", "0"),
        _GOOD.replace("\twidth 4", '\twidth "4"'),
        _GOOD.replace("\tverticalStride 8", "\tverticalStride TRUE"),
        _GOOD.replace("Icon\n", 'Icon "x"\n', 1),
        _GOOD.replace("\theight 5", "\theight"),
    ],
)
def test_wrong_value_shape_is_an_error(bad: str) -> None:
    found = [d for d in _check(bad) if d.code not in {dg.P05.code, dg.V04.code}]
    assert dg.V05.code in {d.code for d in found}
    assert {d.code for d in found} <= {dg.V05.code, dg.V02.code}


def test_children_under_a_valued_key_are_reported() -> None:
    top = _check(_GOOD.replace("themeCount 3", "themeCount 3\n\tsub 1"))
    inner = _check(_GOOD.replace("\theight 5", "\theight 5\n\t\tsub 1"))
    for found in (top, inner):
        assert found
        assert {d.code for d in found} == {dg.V02.code}
        assert {d.severity for d in found} == {Severity.ERROR}
