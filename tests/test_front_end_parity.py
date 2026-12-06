"""Parity of the CLI, MCP and LSP Diagnostics for ``.window`` and ``.playerthemes`` files."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from lsprotocol import types
from mcp.client import Client
from tests.test_reference_declarations import _screen_with
from tests.test_research import _OFF_TIER_2
from tests.test_research import _subject as _research_subject

from soase_validator.cli.main import main
from soase_validator.engine import diagnostics as dg
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Severity
from soase_validator.engine.references import REFERENCE_KINDS
from soase_validator.engine.registry import BlockDef, FieldDef, Node, load_registry
from soase_validator.lsp.server import to_lsp_diagnostic
from soase_validator.mcp_server.app import create_server

_VALUES = {
    "String": '"x"',
    "Integer": "1",
    "Decimal": "0.500000",
    "Boolean": "TRUE",
    "Color": "ff00ff00",
}
_LSP_SEVERITY = {
    Severity.ERROR: types.DiagnosticSeverity.Error,
    Severity.WARNING: types.DiagnosticSeverity.Warning,
    Severity.INFO: types.DiagnosticSeverity.Information,
}
_THEME_BLOCK_BODY = (
    '\ttextureName "tex"\n'
    "\tstartTopLeft [0,1]\n"
    "\twidth 4\n"
    "\theight 5\n"
    "\trowItemCount 6\n"
    "\thorizontalStride 7\n"
    "\tverticalStride 8\n"
)
_THEMES_GOOD = "TXT\nthemeCount 3\n" + "".join(
    f"{name}\n{_THEME_BLOCK_BODY}" for name in ("Icon", "IconOverlay", "Picture", "PlanetIcon")
)


def _engine(tmp_path: Path) -> Engine:
    return Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    _write(root, "soase.json", "{}")
    return root


def _value(field: FieldDef) -> str:
    if field.validation == "Position":
        count = int((field.constraint or "count=2").removeprefix("count="))
        return "[" + ", ".join(["1"] * count) + "]"
    if field.validation in REFERENCE_KINDS:
        return '""'
    return _VALUES[field.validation or ""]


def _render(nodes: tuple[Node, ...], depth: int) -> list[str]:
    lines: list[str] = []
    pad = "\t" * depth
    for node in nodes:
        if isinstance(node, BlockDef):
            lines.append(f"{pad}{node.name}")
            lines.extend(_render(node.children, depth + 1))
        elif isinstance(node, FieldDef):
            lines.append(f"{pad}{node.name} {_value(node)}")
    return lines


def _window_sources() -> tuple[str, str]:
    """Return a screen name and a file text written from its Definition.

    The screen has at least one top-level key, so a missing key and an
    unknown key can be produced at the top level.
    """
    registry = load_registry()
    for name in registry.structure_names:
        structure = registry.structure(name)
        if structure is None or not structure.screen:
            continue
        if any(isinstance(node, FieldDef) for node in structure.children):
            lines = _render(structure.children, 0)
            return structure.screen, "TXT\n" + "\n".join(lines) + "\n"
    raise AssertionError("no bundled screen has a top-level key")


def _bad_window_text(good: str) -> str:
    lines = good.splitlines()
    first_top_level_key = next(i for i, line in enumerate(lines) if i and line[0] != "\t")
    del lines[first_top_level_key]
    lines.append("bogusKey 1")
    return "\n".join(lines) + "\n"


def _mcp(engine: Engine, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with Client(create_server(engine)) as client:
            result = await client.call_tool(tool, arguments)
            assert result.structured_content is not None
            return result.structured_content

    return asyncio.run(run())


def _assert_parity(file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> list[str]:
    """Check that all three front ends agree on a file; return its codes."""
    engine = _engine(tmp_path)
    found: list[Diagnostic] = engine.validate_file(file)

    main(["validate", str(file), "--format", "json"], _engine(tmp_path))
    cli = json.loads(capsys.readouterr().out)["diagnostics"]
    mcp = _mcp(_engine(tmp_path), "validate", {"path": str(file)})["files"][str(file)]
    assert cli == mcp
    assert len(mcp) == len(found)

    for item, source in zip(mcp, found, strict=True):
        lsp = to_lsp_diagnostic(source)
        assert item["code"] == lsp.code == source.code
        assert re.fullmatch(r"SOASE-[PVRCMDX]\d{2}", item["code"])
        assert item["severity"] == source.severity.value
        assert lsp.severity == _LSP_SEVERITY[source.severity]
        assert item["message"] == lsp.message
        assert item["line"] == lsp.range.start.line + 1
        assert item["column"] == lsp.range.start.character + 1
    return [item["code"] for item in mcp]


def test_window_file_diagnostics_are_identical_in_all_front_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    screen, good = _window_sources()
    project = _project(tmp_path)
    accepted = _write(project, f"{screen}.window", good)
    flawed = _write(project, f"sub/{screen}.window", _bad_window_text(good))

    assert _assert_parity(accepted, tmp_path, capsys) == []
    codes = _assert_parity(flawed, tmp_path, capsys)

    found = _engine(tmp_path).validate_file(flawed)
    assert {(d.code, d.severity) for d in found} == {
        (dg.V02.code, Severity.ERROR),
        (dg.V04.code, Severity.WARNING),
    }
    assert len(codes) == len(found)


def test_window_file_without_a_screen_definition_is_identical_in_all_front_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _screen, good = _window_sources()
    file = _write(_project(tmp_path), "NoSuchScreen.window", good)

    assert _assert_parity(file, tmp_path, capsys) == [dg.V09.code]


def test_player_themes_diagnostics_are_identical_in_all_front_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    _write(project, "Textures/tex.dds", "")
    accepted = _write(project, "a.playerThemes", _THEMES_GOOD)
    flawed_text = _THEMES_GOOD.replace("themeCount 3\n", "") + "bogusKey 1\n"
    flawed = _write(project, "b.playerThemes", flawed_text)

    assert _assert_parity(accepted, tmp_path, capsys) == []
    _assert_parity(flawed, tmp_path, capsys)

    found = _engine(tmp_path).validate_file(flawed)
    assert {(d.code, d.severity) for d in found} == {
        (dg.V02.code, Severity.ERROR),
        (dg.V04.code, Severity.WARNING),
    }


def test_text_mesh_file_gets_no_definition_diagnostics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "TXT2\nSinsArchiveVersion 194\nNumVertices 3\nNumTriangles 1\nbogusKey 1\n"
    file = _write(_project(tmp_path), "a.mesh", text)

    codes = _assert_parity(file, tmp_path, capsys)

    assert not [c for c in codes if c.startswith(("SOASE-V", "SOASE-P", "SOASE-R"))]


def test_research_mismatch_diagnostic_is_identical_in_all_front_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _write(_project(tmp_path), "GameInfo/a.entity", _research_subject(_OFF_TIER_2))

    codes = _assert_parity(file, tmp_path, capsys)

    assert dg.V10.code in codes
    found = [d for d in _engine(tmp_path).validate_file(file) if d.code == dg.V10.code]
    assert [d.severity for d in found] == [Severity.INFO]


def test_unresolved_window_brush_is_identical_in_all_front_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    screen, template = _screen_with(load_registry(), "Brush")
    project = _project(tmp_path)
    file = _write(project, f"{screen}.window", template.replace("{value}", "GoneBrush"))

    codes = _assert_parity(file, tmp_path, capsys)

    assert codes == [dg.R01.code]
    (found,) = _engine(tmp_path).validate_file(file)
    assert found.severity is dg.R01.severity
    assert found.message == "Unresolved Brush reference 'GoneBrush'"
