"""Tests for the ``validate`` command."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client

from soase_validator.cli.main import main
from soase_validator.engine.diagnostics import C03, C05, R01, V02
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Position, Range, Severity
from soase_validator.engine.registry import load_registry_from_texts
from soase_validator.mcp_server.app import create_server

BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "{name}"\n'
BAD_FOO = "TXT\nunknownKey 1\n"


def _engine(tmp_path: Path) -> Engine:
    structures = [
        {
            "name": "Root",
            "extension": ".foo",
            "children": [{"node": "field", "name": "b", "validation": "Brush"}],
        }
    ]
    return Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
        registry=load_registry_from_texts({"s.json": json.dumps({"structures": structures})}),
    )


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _project(tmp_path: Path, **settings: object) -> Path:
    root = tmp_path / "project"
    _write(root, "soase.json", json.dumps(settings))
    return root


def _call(engine: Engine, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with Client(create_server(engine)) as client:
            result = await client.call_tool(tool, arguments)
            assert result.structured_content is not None
            return result.structured_content

    return asyncio.run(run())


def _json_diagnostics(capsys: pytest.CaptureFixture[str]) -> list[dict[str, Any]]:
    return json.loads(capsys.readouterr().out)["diagnostics"]


def test_a_file_gives_the_diagnostics_of_the_mcp_tool(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    file = _write(project, "a.foo", BAD_FOO)

    code = main(["validate", str(file), "--format", "json"], _engine(tmp_path))

    expected = _call(_engine(tmp_path), "validate", {"path": str(file)})["files"][str(file)]
    assert expected
    assert code == 1
    assert _json_diagnostics(capsys) == expected


def test_a_directory_gives_the_diagnostics_of_the_mcp_tool(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    _write(project, "bad.foo", BAD_FOO)
    _write(project, "good.foo", "TXT\n")

    code = main(["validate", str(project), "--format", "json"], _engine(tmp_path))

    files = _call(_engine(tmp_path), "validate", {"path": str(project)})["files"]
    expected = [item for found in files.values() for item in found]
    assert expected
    assert code == 1
    assert _json_diagnostics(capsys) == expected


def test_json_items_carry_the_mcp_fields(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    file = _write(project, "a.foo", BAD_FOO)

    main(["validate", str(file), "--format", "json"], _engine(tmp_path))

    first = _json_diagnostics(capsys)[0]
    assert set(first) >= {"file", "line", "column", "severity", "code", "message"}
    assert first["file"] == str(file)
    assert first["code"] == V02.code
    assert first["line"] == 2 and first["column"] >= 1


def test_text_lines_use_one_based_positions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    file = _write(project, "a.foo", BAD_FOO)
    found = _engine(tmp_path).validate_file(file)[0]

    code = main(["validate", str(file)], _engine(tmp_path))

    captured = capsys.readouterr()
    start = found.range.start
    expected = (
        f"{file}:{start.line + 1}:{start.col + 1}: "
        f"{found.severity.value} {found.code} {found.message}"
    )
    assert code == 1
    assert captured.out.splitlines() == [expected]
    assert "1 diagnostics, 1 errors" in captured.err


def test_clean_input_exits_zero_with_no_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    file = _write(project, "a.foo", "TXT\n")

    code = main(["validate", str(file)], _engine(tmp_path))

    assert code == 0
    assert capsys.readouterr().out == ""


def test_warnings_alone_exit_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project = _project(tmp_path, layers=["../missing-parent"])
    file = _write(project, "a.foo", "TXT\n")

    code = main(["validate", str(file), "--format", "json"], _engine(tmp_path))

    severities = {item["severity"] for item in _json_diagnostics(capsys)}
    assert "warning" in severities
    assert "error" not in severities
    assert code == 0


@pytest.mark.parametrize(("fail_on", "expected"), [("error", 0), ("warning", 1), ("info", 1)])
def test_fail_on_sets_the_lowest_severity_that_fails(
    tmp_path: Path, fail_on: str, expected: int
) -> None:
    project = _project(tmp_path, layers=["../missing-parent"])
    file = _write(project, "a.foo", "TXT\n")

    code = main(["validate", str(file), "--fail-on", fail_on], _engine(tmp_path))

    assert code == expected


class _InfoOnlyEngine:
    """Engine stand-in that reports one info Diagnostic for any file."""

    def validate_file(self, path: Path) -> list[Diagnostic]:
        """Return one info Diagnostic on the first line of ``path``."""
        start = Position(0, 0)
        return [Diagnostic(path, Range(start, start), Severity.INFO, C03.code, "info")]


@pytest.mark.parametrize(("fail_on", "expected"), [("error", 0), ("warning", 0), ("info", 1)])
def test_fail_on_info_fails_on_info_alone(tmp_path: Path, fail_on: str, expected: int) -> None:
    file = _write(tmp_path, "a.foo", "TXT\n")

    code = main(["validate", str(file), "--fail-on", fail_on], _InfoOnlyEngine())  # type: ignore[arg-type]

    assert code == expected


def test_min_severity_filters_the_output_and_the_exit_status(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path, layers=["../missing-parent"])
    file = _write(project, "a.foo", "TXT\n")

    code = main(
        ["validate", str(file), "--format", "json", "--min-severity", "error", "--fail-on", "info"],
        _engine(tmp_path),
    )

    assert _json_diagnostics(capsys) == []
    assert code == 0


@pytest.mark.parametrize(("minimum", "expected"), [("warning", 0), ("info", 1)])
def test_min_severity_keeps_findings_at_or_above_it(
    tmp_path: Path, minimum: str, expected: int
) -> None:
    file = _write(tmp_path, "a.foo", "TXT\n")

    code = main(
        ["validate", str(file), "--min-severity", minimum, "--fail-on", "info"],
        _InfoOnlyEngine(),  # type: ignore[arg-type]
    )

    assert code == expected


def test_min_severity_applies_to_the_report_and_keeps_the_validated_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path, layers=["../missing-parent"])
    file = _write(project, "a.foo", "TXT\n")
    report = tmp_path / "report.json"

    code = main(
        [
            "validate",
            str(file),
            "--format",
            "json",
            "--output",
            str(report),
            "--min-severity",
            "error",
        ],
        _engine(tmp_path),
    )

    written = json.loads(report.read_text(encoding="utf-8"))
    assert code == 0
    assert "1 files validated, 0 errors, 0 warnings, 0 info" in capsys.readouterr().out
    assert written["files_validated"] == 1
    assert written["files"] == {}
    assert written["counts"] == {"error": 0, "warning": 0, "info": 0}


def test_min_severity_matches_the_mcp_tool(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path, layers=["../missing-parent"])
    file = _write(project, "a.foo", BAD_FOO)

    main(["validate", str(file), "--format", "json", "--min-severity", "error"], _engine(tmp_path))
    expected = _call(_engine(tmp_path), "validate", {"path": str(file), "min_severity": "error"})[
        "files"
    ][str(file)]

    assert expected
    assert {item["severity"] for item in expected} == {"error"}
    assert _json_diagnostics(capsys) == expected


def test_min_severity_rejects_an_unknown_severity(tmp_path: Path) -> None:
    file = _write(_project(tmp_path), "a.foo", "TXT\n")

    with pytest.raises(SystemExit) as raised:
        main(["validate", str(file), "--min-severity", "fatal"], _engine(tmp_path))

    assert raised.value.code == 2


def test_fail_on_rejects_an_unknown_severity(tmp_path: Path) -> None:
    project = _project(tmp_path)
    file = _write(project, "a.foo", "TXT\n")

    with pytest.raises(SystemExit) as raised:
        main(["validate", str(file), "--fail-on", "fatal"], _engine(tmp_path))

    assert raised.value.code == 2


def test_a_missing_path_is_reported_on_stderr_with_a_non_zero_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.foo"

    code = main(["validate", str(missing)], _engine(tmp_path))

    captured = capsys.readouterr()
    assert code != 0
    assert captured.out == ""
    assert f"error: path does not exist: {missing}" in captured.err


def test_an_unknown_game_version_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)

    code = main(["validate", str(project), "--game-version", "nope"], _engine(tmp_path))

    assert code != 0
    assert "unknown game version 'nope'" in capsys.readouterr().err


def test_a_known_game_version_is_accepted(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _write(project, "a.foo", "TXT\n")

    code = main(["validate", str(project), "--game-version", "vanilla"], _engine(tmp_path))

    assert code == 0


def test_without_paths_the_path_option_selects_the_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    _write(project, "a.foo", BAD_FOO)

    code = main(["validate", "--path", str(project)], _engine(tmp_path))

    assert code == 1
    assert V02.code in capsys.readouterr().out


def test_without_a_reference_root_unresolved_references_are_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    parent = tmp_path / "parent"
    _write(parent, "Window/p.brushes", BRUSHES.format(name="ParentBrush"))
    project = _project(tmp_path, layers=["../parent"])
    good = _write(project, "good.foo", 'TXT\nb "ParentBrush"\n')
    bad = _write(project, "bad.foo", 'TXT\nb "BaseGameBrush"\n')

    code = main(["validate", str(project), "--format", "json"], _engine(tmp_path))

    found = {(item["file"], item["code"]) for item in _json_diagnostics(capsys)}
    assert (str(bad), R01.code) in found
    assert not any(file == str(good) for file, _ in found)
    assert code == 0


def test_a_reference_to_a_base_game_name_is_unresolved_for_the_project_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = _project(tmp_path)
    bad = _write(project, "bad.foo", 'TXT\nb "BaseGameBrush"\n')

    code = main(["validate", str(bad)], _engine(tmp_path))

    assert code == 0
    assert R01.code in capsys.readouterr().out


def test_a_file_outside_every_mod_root_warns_and_exits_zero_in_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _write(tmp_path / "loose", "GameInfo/Test.foo", BAD_FOO)

    code = main(["validate", str(file), "--format", "json"], _engine(tmp_path))

    items = _json_diagnostics(capsys)
    assert [item["code"] for item in items] == [C05.code]
    assert items[0]["severity"] == "warning"
    assert items[0]["file"] == str(file)
    assert items[0]["line"] == 1 and items[0]["column"] == 1
    assert code == 0


def test_a_file_outside_every_mod_root_warns_in_text(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = _write(tmp_path / "loose", "GameInfo/Test.foo", BAD_FOO)

    code = main(["validate", str(file)], _engine(tmp_path))

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert lines[0].startswith(f"{file}:1:1: warning {C05.code} ")
    assert code == 0


def test_a_directory_outside_every_mod_root_warns_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "loose"
    _write(folder, "GameInfo/Test.foo", BAD_FOO)
    _write(folder, "GameInfo/Other.foo", BAD_FOO)

    code = main(["validate", str(folder), "--format", "json"], _engine(tmp_path))

    items = _json_diagnostics(capsys)
    assert [item["code"] for item in items] == [C05.code]
    assert items[0]["file"] == str(folder)
    assert code == 0


def test_the_mcp_tools_report_the_outside_warning(tmp_path: Path) -> None:
    folder = tmp_path / "loose"
    file = _write(folder, "Test.foo", BAD_FOO)

    single = _call(_engine(tmp_path), "validate", {"path": str(file)})["files"][str(file)]
    grouped = _call(_engine(tmp_path), "validate", {"path": str(folder)})["files"]

    assert [item["code"] for item in single] == [C05.code]
    assert list(grouped) == [str(folder)]
    assert [item["code"] for item in grouped[str(folder)]] == [C05.code]
