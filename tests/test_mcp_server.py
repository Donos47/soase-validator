"""Tests of the MCP server core tools through the SDK in-memory client."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError

from soase_validator import __version__
from soase_validator.engine.diagnostics import (
    ALL_CODES,
    C02,
    C05,
    M01,
    M02,
    M03,
    M04,
    SEVERITY_DESCRIPTIONS,
    V02,
)
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Position, Range, Severity
from soase_validator.engine.registry import load_registry_from_texts, structure_to_json
from soase_validator.engine.versions import GameVersion, unverified_tokens
from soase_validator.mcp_server.app import create_server, diagnostic_to_dict
from soase_validator.reports import code_info_to_dict

BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "{name}"\n'
BAD_FOO = "TXT\nunknownKey 1\n"
MANIFEST = "TXT2\nSinsArchiveVersion 194\nbrushCount 0\n"


def _engine(tmp_path: Path) -> Engine:
    structures = [
        {
            "name": "Root",
            "extension": ".foo",
            "help": "Root help.",
            "children": [{"node": "field", "name": "b", "validation": "Brush", "help": "A b."}],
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


def _call(engine: Engine, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with Client(create_server(engine)) as client:
            result = await client.call_tool(tool, arguments)
            assert not result.is_error, result
            assert result.structured_content is not None
            return result.structured_content

    return asyncio.run(run())


def test_tools_are_registered(tmp_path: Path) -> None:
    async def run() -> tuple[set[str], set[str], set[str]]:
        async with Client(create_server(_engine(tmp_path))) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
            resources = {str(item.uri) for item in (await client.list_resources()).resources}
            templates = {
                item.uri_template
                for item in (await client.list_resource_templates()).resource_templates
            }
            return tools, resources, templates

    tools, resources, templates = asyncio.run(run())
    assert tools == {
        "validate",
        "diagnostic_codes",
        "describe",
        "get_config",
        "configure",
        "edit_layers",
        "manifest_sync",
        "research_standardize",
    }
    assert resources == {"soase://diagnostic-codes"}
    assert templates == {"soase://definitions/{structure}"}


def test_tool_annotations(tmp_path: Path) -> None:
    async def run() -> dict[str, Any]:
        async with Client(create_server(_engine(tmp_path))) as client:
            return {tool.name: tool.annotations for tool in (await client.list_tools()).tools}

    annotations = asyncio.run(run())

    for name in ("diagnostic_codes", "describe", "get_config"):
        assert annotations[name].read_only_hint is True
        assert annotations[name].idempotent_hint is True
        assert annotations[name].open_world_hint is False
    validate = annotations["validate"]
    assert validate.read_only_hint is False
    assert validate.destructive_hint is False
    assert validate.idempotent_hint is True
    assert validate.open_world_hint is False
    expected_idempotent = {
        "configure": True,
        "edit_layers": False,
        "manifest_sync": True,
        "research_standardize": True,
    }
    for name, idempotent in expected_idempotent.items():
        assert annotations[name].read_only_hint is False
        assert annotations[name].destructive_hint is True
        assert annotations[name].idempotent_hint is idempotent
        assert annotations[name].open_world_hint is False


def test_initialize_reports_instructions_and_the_package_version(tmp_path: Path) -> None:
    async def run() -> tuple[str, str]:
        async with Client(create_server(_engine(tmp_path))) as client:
            assert client.instructions is not None
            return client.instructions, client.server_info.version

    instructions, version = asyncio.run(run())

    assert version == __version__
    for term in ("Layer", "Chain", "Reference Root", "Mod Root"):
        assert term in instructions
    for severity in Severity:
        assert f"- {severity.value}: {SEVERITY_DESCRIPTIONS[severity]}" in instructions
    workflow = instructions[instructions.index("Workflow:") :]
    assert workflow.index("get_config") < workflow.index("validate")
    assert workflow.index("validate") < workflow.index("diagnostic_codes")
    assert workflow.index("diagnostic_codes") < workflow.index("describe")


def test_validate_file_matches_engine_with_one_based_positions(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    file = _write(tmp_path, "a.foo", BAD_FOO)

    result = _call(engine, "validate", {"path": str(file)})
    expected = engine.validate_file(file)

    assert expected
    assert list(result["files"]) == [str(file)]
    found = result["files"][str(file)]
    assert len(found) == len(expected)
    first = found[0]
    assert set(first) >= {"file", "line", "column", "severity", "code", "message"}
    assert first["code"] == expected[0].code
    assert first["line"] == expected[0].range.start.line + 1
    assert first["column"] == expected[0].range.start.col + 1
    assert first["severity"] == expected[0].severity.value
    assert result["summary"] == {"error": len(expected), "warning": 0, "info": 0}
    assert list(result["codes"]) == [V02.code]
    legend = result["codes"][V02.code]
    assert legend["severity"] == V02.severity.value
    assert legend["title"] == V02.title
    assert legend["explanation"] == V02.explanation
    assert "code" not in legend


def test_validate_file_uses_supplied_text(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    file = _write(tmp_path, "a.foo", "TXT\n")

    clean = _call(engine, "validate", {"path": str(file)})
    dirty = _call(engine, "validate", {"path": str(file), "text": BAD_FOO})

    assert clean["files"] == {str(file): []}
    assert clean["summary"] == {"error": 0, "warning": 0, "info": 0}
    assert clean["codes"] == {}
    assert dirty["files"][str(file)]


def test_validate_directory_groups_by_file(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    bad = _write(tmp_path, "bad.foo", BAD_FOO)
    good = _write(tmp_path, "good.foo", "TXT\n")

    result = _call(engine, "validate", {"path": str(tmp_path)})

    assert result["files"][str(good)] == []
    assert result["files"][str(bad)]
    assert result["summary"]["error"] == len(result["files"][str(bad)])


def test_validate_rejects_text_for_a_directory_and_a_bad_min_severity(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    file = _write(tmp_path, "a.foo", "TXT\n")

    assert _fail(engine, "validate", {"path": str(tmp_path), "text": "TXT\n"})
    assert _fail(engine, "validate", {"path": str(file), "min_severity": "fatal"})
    with pytest.raises(ToolError, match="text cannot be used with a directory"):
        _tools(engine)["validate"](str(tmp_path), "TXT\n")


def test_validate_min_severity_filters_findings_summary_codes_and_report(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    folder = tmp_path / "loose"
    file = _write(folder, "a.foo", BAD_FOO)
    report = tmp_path / "report.json"

    everything = _call(engine, "validate", {"path": str(file)})
    errors = _call(engine, "validate", {"path": str(file), "min_severity": "error"})
    info_only = _call(engine, "validate", {"path": str(file), "min_severity": "info"})
    written = _call(
        engine,
        "validate",
        {"path": str(file), "min_severity": "error", "output_path": str(report)},
    )

    assert [item["code"] for item in everything["files"][str(file)]] == [C05.code]
    assert everything["summary"] == {"error": 0, "warning": 1, "info": 0}
    assert errors["files"] == {str(file): []}
    assert errors["summary"] == {"error": 0, "warning": 0, "info": 0}
    assert errors["codes"] == {}
    assert info_only == everything
    assert written["summary"] == errors["summary"]
    assert written["codes"] == {}
    assert written["files_validated"] == 0
    assert json.loads(report.read_text(encoding="utf-8"))["files"] == {}


def test_validate_reports_manifest_codes_for_a_directory_and_a_manifest_file(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    manifest = _write(
        tmp_path,
        "entity.manifest",
        'TXT\nentityNameCount 5\nentityName "a.entity"\nentityName "a.entity"\n'
        'entityName "gone.entity"\n',
    )
    _write(tmp_path, "GameInfo/a.entity", "TXT\n")
    unlisted = _write(tmp_path, "GameInfo/b.entity", "TXT\n")

    directory = _call(engine, "validate", {"path": str(tmp_path)})
    single = _call(engine, "validate", {"path": str(manifest)})
    mod_file = _call(engine, "validate", {"path": str(unlisted)})

    on_manifest = {item["code"] for item in directory["files"][str(manifest)]}
    assert on_manifest == {M02.code, M03.code, M04.code}
    assert M01.code in [item["code"] for item in directory["files"][str(unlisted)]]
    assert {item["code"] for item in single["files"][str(manifest)]} == on_manifest
    assert list(single["files"]) == [str(manifest)]
    assert M01.code in [item["code"] for item in mod_file["files"][str(unlisted)]]
    assert set(single["codes"]) == on_manifest
    assert set(directory["codes"]) >= {M01.code, M02.code, M03.code, M04.code}


def test_describe_a_field_a_structure_and_the_entity_types(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    version = {"game_version": "rebellion-1.98"}

    found = _call(engine, "describe", {"structure": "Root", "field": "b", **version})
    missing = _call(engine, "describe", {"structure": "Root", "field": "zz", **version})
    unknown = _call(engine, "describe", {"structure": "Nope", "field": "b", **version})
    structure = _call(engine, "describe", {"structure": "Root"})
    types = _call(engine, "describe", version)

    assert found["found"] is True
    assert found["help"]["help"] == "A b."
    assert missing == {"found": False, "help": None}
    assert unknown == {"found": False, "help": None}
    assert structure["structure"] == "Root"
    assert structure["definition"] == engine.structure_definition("Root")
    assert types == {
        "game_version": "rebellion-1.98",
        "entity_types": engine.entity_types(GameVersion.REBELLION_198),
    }


def test_describe_rejects_bad_requests(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    assert _fail(engine, "describe", {"field": "b"})
    assert _fail(engine, "describe", {"structure": "Nope"})
    assert _fail(engine, "describe", {"game_version": "x"})
    assert _fail(engine, "describe", {"structure": "Root", "field": "b", "game_version": "x"})


def test_diagnostic_codes_lists_filters_and_reports_unknown_codes(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    everything = _call(engine, "diagnostic_codes", {})
    chosen = _call(engine, "diagnostic_codes", {"codes": [V02.code.lower(), "nope99", V02.code]})

    assert [item["code"] for item in everything["codes"]] == [info.code for info in ALL_CODES]
    assert everything["unknown"] == []
    assert chosen["codes"] == [code_info_to_dict(V02)]
    assert chosen["unknown"] == ["NOPE99"]
    assert chosen["codes"][0]["explanation"] == V02.explanation


def test_diagnostic_codes_resource_lists_severities_and_codes(tmp_path: Path) -> None:
    async def run() -> Any:
        async with Client(create_server(_engine(tmp_path))) as client:
            return await client.read_resource("soase://diagnostic-codes")

    data = json.loads(asyncio.run(run()).contents[0].text)

    assert data["severities"] == {
        severity.value: SEVERITY_DESCRIPTIONS[severity] for severity in Severity
    }
    assert [item["code"] for item in data["codes"]] == [info.code for info in ALL_CODES]


def test_manifest_sync_is_dry_run_by_default(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    manifest = _write(tmp_path, "entity.manifest", "TXT2\nSinsArchiveVersion 194\nentityCount 0\n")
    _write(tmp_path, "GameInfo/x.brushes", BRUSHES.format(name="a"))
    _write(tmp_path, "GameInfo/ship.entity", "TXT\n")
    before = manifest.read_text(encoding="utf-8")

    checked = _call(engine, "validate", {"path": str(tmp_path)})
    dry = _call(engine, "manifest_sync", {"path": str(tmp_path)})

    assert dry["dry_run"] is True
    assert dry["backups"] == []
    assert manifest.read_text(encoding="utf-8") == before
    assert str(manifest) in checked["files"]

    written = _call(engine, "manifest_sync", {"path": str(tmp_path), "write": True})
    assert written["dry_run"] is False
    assert written["edits"]
    assert len(written["backups"]) == len(written["edits"])


def test_definition_resource(tmp_path: Path) -> None:
    async def run() -> tuple[Any, Any]:
        async with Client(create_server(_engine(tmp_path))) as client:
            ok = await client.read_resource("soase://definitions/Root")
            try:
                bad = await client.read_resource("soase://definitions/Nope")
            except Exception as error:
                bad = error
            return ok, bad

    ok, bad = asyncio.run(run())
    data = json.loads(ok.contents[0].text)
    assert data["name"] == "Root"
    assert data["children"][0]["name"] == "b"
    assert isinstance(bad, Exception)


def _fail(engine: Engine, tool: str, arguments: dict[str, Any]) -> bool:
    async def run() -> bool:
        async with Client(create_server(engine)) as client:
            return (await client.call_tool(tool, arguments)).is_error

    return asyncio.run(run())


def test_configure_writes_the_project_reference_root_and_get_config_reports_it(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    (tmp_path / "base").mkdir()

    written = _call(engine, "configure", {"reference_root": "../base", "path": str(project)})
    report = _call(engine, "get_config", {"path": str(project)})

    assert Path(written["file"]) == project / "soase.json"
    assert written["user_file"] is None
    assert json.loads((project / "soase.json").read_text(encoding="utf-8")) == {
        "referenceRoots": {"rebellion-1.98": "../base"}
    }
    setting = next(s for s in report["settings"] if s["name"] == "referenceRoots.rebellion-1.98")
    assert setting["source"] == "project"
    assert setting["source_file"] == str(project / "soase.json")
    assert report["reference_roots_found"] == {"rebellion-1.98": True}
    assert [layer["kind"] for layer in report["chain"]][0] == "game"
    assert all(layer["found"] for layer in report["chain"])


def test_configure_user_writes_the_user_file_and_leaves_the_project_alone(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    user_file = engine.user_config_file
    options = {"reference_root": str(tmp_path / "absent"), "path": str(tmp_path), "user": True}

    written = _call(engine, "configure", options)
    kept = _call(engine, "configure", {**options, "reference_root": str(tmp_path / "other")})
    saved = json.loads(user_file.read_text(encoding="utf-8"))
    with_project_value = _call(engine, "configure", {**options, "language": "de"})

    assert written["file"] is None
    assert Path(written["user_file"]) == user_file
    assert written["set"] == ["defaultReferenceRoots.rebellion-1.98"]
    assert [w["message"] for w in written["warnings"]] == [
        f"Reference Root does not exist: {tmp_path / 'absent'}"
    ]
    assert written["warnings"][0]["code"] == C02.code
    assert kept["file"] is None
    assert saved["defaultReferenceRoots"] == {"rebellion-1.98": str(tmp_path / "other")}
    assert Path(with_project_value["file"]) == tmp_path / "soase.json"
    assert "language" in with_project_value["set"]
    assert json.loads((tmp_path / "soase.json").read_text(encoding="utf-8")) == {"language": "de"}
    assert _fail(engine, "configure", {**options, "reference_root": " "})


def test_configure_user_without_a_reference_root_has_no_effect(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    result = _call(engine, "configure", {"path": str(tmp_path), "language": "de", "user": True})

    assert result["user_file"] is None
    assert result["set"] == ["language"]
    assert not engine.user_config_file.exists()


def test_edit_layers_add_move_reorder_remove(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    for name in ("a", "b", "c"):
        (tmp_path / name).mkdir()
    base = {"path": str(tmp_path)}

    added = _call(engine, "edit_layers", {"action": "add", "layers": ["a", "b", "c"], **base})
    assert added["layers"] == ["a", "b", "c"]
    names = [layer["name"] for layer in added["chain"]]
    assert names.index("a") < names.index("b") < names.index("c")
    assert all(layer["found"] for layer in added["chain"])

    moved = _call(engine, "edit_layers", {"action": "move", "layers": ["c"], "index": 0, **base})
    assert moved["layers"] == ["c", "a", "b"]

    reordered = _call(
        engine, "edit_layers", {"action": "reorder", "layers": ["b", "c", "a"], **base}
    )
    assert reordered["layers"] == ["b", "c", "a"]

    removed = _call(engine, "edit_layers", {"action": "remove", "layers": ["c"], **base})
    assert removed["layers"] == ["b", "a"]
    saved = json.loads((tmp_path / "soase.json").read_text(encoding="utf-8"))
    assert saved["layers"] == ["b", "a"]


def test_edit_layers_reports_missing_layer_and_rejects_bad_requests(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    base = {"path": str(tmp_path)}

    added = _call(engine, "edit_layers", {"action": "add", "layers": ["gone"], **base})

    assert [layer["found"] for layer in added["chain"] if layer["name"] == "gone"] == [False]
    assert _fail(engine, "edit_layers", {"action": "reorder", "layers": ["x"], **base})
    assert _fail(engine, "edit_layers", {"action": "remove", "layers": ["nope"], **base})
    assert _fail(engine, "edit_layers", {"action": "move", "layers": ["gone"], **base})
    assert _fail(engine, "edit_layers", {"action": "swap", "layers": ["gone"], **base})


def _tools(engine: Engine) -> dict[str, Any]:
    """Return the registered tool functions by name for direct calls."""
    server = create_server(engine)
    names = (
        "validate",
        "diagnostic_codes",
        "describe",
        "manifest_sync",
        "research_standardize",
        "get_config",
        "edit_layers",
        "configure",
    )
    return {name: server._tool_manager.get_tool(name).fn for name in names}


def _diagnostic(
    file: Path, start: tuple[int, int], end: tuple[int, int], severity: Severity = Severity.ERROR
) -> Diagnostic:
    return Diagnostic(
        file=file,
        range=Range(Position(*start), Position(*end)),
        severity=severity,
        code=V02.code,
        message="message",
    )


def test_diagnostic_to_dict_converts_to_one_based_positions(tmp_path: Path) -> None:
    file = tmp_path / "a.foo"

    result = diagnostic_to_dict(_diagnostic(file, (0, 0), (2, 4), Severity.WARNING))

    assert result == {
        "file": str(file),
        "line": 1,
        "column": 1,
        "end_line": 3,
        "end_column": 5,
        "severity": "warning",
        "code": V02.code,
        "message": "message",
    }
    assert json.loads(json.dumps(result)) == result


def test_structure_to_json_is_json_serializable_and_omits_unset_attributes() -> None:
    registry = load_registry_from_texts(
        {
            "s.json": json.dumps(
                {
                    "structures": [
                        {
                            "name": "Root",
                            "extension": ".foo",
                            "help": "Root help.",
                            "children": [{"node": "field", "name": "b", "validation": "Brush"}],
                        },
                        {"name": "Bare", "children": []},
                    ]
                }
            )
        }
    )

    root = registry.structure("Root")
    bare = registry.structure("Bare")
    assert root is not None
    assert bare is not None
    data = structure_to_json(root)

    assert json.loads(json.dumps(data)) == data
    assert data["name"] == "Root"
    assert data["extension"] == ".foo"
    assert data["children"][0]["name"] == "b"
    assert structure_to_json(bare) == {"name": "Bare", "children": []}


def test_direct_tool_calls_match_the_client_results(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    file = _write(tmp_path, "a.foo", BAD_FOO)
    tools = _tools(engine)

    assert tools["validate"](str(file)) == _call(engine, "validate", {"path": str(file)})
    assert tools["validate"](str(tmp_path)) == _call(engine, "validate", {"path": str(tmp_path)})
    arguments = {"structure": "Root", "field": "b", "game_version": "rebellion-1.98"}
    assert tools["describe"](**arguments) == _call(engine, "describe", arguments)
    assert tools["diagnostic_codes"]([V02.code]) == _call(
        engine, "diagnostic_codes", {"codes": [V02.code]}
    )
    assert tools["manifest_sync"](str(tmp_path)) == _call(
        engine, "manifest_sync", {"path": str(tmp_path)}
    )
    assert tools["get_config"](str(tmp_path)) == _call(
        engine, "get_config", {"path": str(tmp_path)}
    )


def test_direct_config_tools_write_project_files(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    (tmp_path / "base").mkdir()
    (project / "a").mkdir()
    tools = _tools(engine)

    written = tools["configure"](str(project), reference_root="../base")
    edited = tools["edit_layers"]("add", ["a"], None, str(project))

    assert written["config"]["reference_roots_found"] == {"rebellion-1.98": True}
    assert edited["layers"] == ["a"]
    saved = json.loads((project / "soase.json").read_text(encoding="utf-8"))
    assert saved["layers"] == ["a"]
    assert saved["referenceRoots"] == {"rebellion-1.98": "../base"}


def test_configure_creates_project_file_and_reports_effective_config(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    (tmp_path / "base").mkdir()

    result = _call(
        engine,
        "configure",
        {
            "path": str(project),
            "game_version": "rebellion-1.98",
            "reference_root": "../base",
            "layers": ["parent"],
            "language": "de",
        },
    )

    assert result["created"] is True
    assert result["file"] == str(project / "soase.json")
    assert set(result["set"]) == {
        "gameVersion",
        "language",
        "layers",
        "referenceRoots.rebellion-1.98",
    }
    assert result["skipped"] == []
    assert result["config"]["reference_roots_found"] == {"rebellion-1.98": True}
    assert [layer["found"] for layer in result["config"]["chain"] if layer["name"] == "parent"] == [
        False
    ]
    saved = json.loads((project / "soase.json").read_text(encoding="utf-8"))
    assert saved["language"] == "de"
    assert saved["layers"] == ["parent"]


def test_configure_skips_conflicts_until_overwrite(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    file = tmp_path / "soase.json"
    file.write_text(json.dumps({"language": "fr", "disabledCodes": [V02.code]}), encoding="utf-8")
    arguments = {"path": str(tmp_path), "language": "de", "layers": ["a"]}

    first = _call(engine, "configure", arguments)
    assert first["created"] is False
    assert first["skipped"] == ["language"]
    assert first["set"] == ["layers"]

    second = _call(engine, "configure", {**arguments, "overwrite": True})
    assert second["set"] == ["language"]
    assert second["unchanged"] == ["layers"]
    saved = json.loads(file.read_text(encoding="utf-8"))
    assert saved["language"] == "de"
    assert saved["disabledCodes"] == [V02.code]


def test_configure_writes_mod_roots_and_reports_the_user_default_root(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    default = tmp_path / "game"
    engine.set_reference_root(project, GameVersion.REBELLION_198, str(default), user=True)

    result = _call(engine, "configure", {"path": str(project), "mod_roots": ["content"]})

    assert result["set"] == ["modRoots"]
    assert result["default_reference_root"] == str(default)
    saved = json.loads((project / "soase.json").read_text(encoding="utf-8"))
    assert saved == {"modRoots": ["content"]}


def test_configure_rejects_blank_mod_roots(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    assert _fail(engine, "configure", {"path": str(tmp_path), "mod_roots": [" "]})
    assert not (tmp_path / "soase.json").exists()


def test_direct_configure_uses_the_working_directory_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    monkeypatch.chdir(project)

    result = _tools(engine)["configure"](language="en")

    assert result["file"] == str(project / "soase.json")
    assert result["set"] == ["language"]


def test_configure_rejects_bad_input_and_writes_nothing(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    base = {"path": str(tmp_path)}

    assert _fail(engine, "configure", {**base, "game_version": "nope"})
    assert _fail(engine, "configure", {**base, "language": "../x"})
    assert _fail(engine, "configure", {**base, "layers": ["ok", " "]})
    assert _fail(engine, "configure", {**base, "reference_root": " "})
    assert _fail(engine, "configure", {"path": str(tmp_path / "missing")})
    assert not (tmp_path / "soase.json").exists()


def test_direct_tools_reject_bad_arguments(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    tools = _tools(engine)

    with pytest.raises(ToolError, match="unknown game version"):
        tools["describe"](game_version="nope")
    with pytest.raises(ToolError, match="unknown game version"):
        tools["describe"]("Root", "b", "nope")
    with pytest.raises(ToolError, match="unknown game version"):
        tools["configure"](str(tmp_path), game_version="nope")
    with pytest.raises(ToolError, match="field requires structure"):
        tools["describe"](field="b")
    with pytest.raises(ToolError, match="unknown structure"):
        tools["describe"]("Nope")
    with pytest.raises(ToolError, match="min_severity"):
        tools["validate"](str(tmp_path), min_severity="fatal")


def test_unknown_field_and_structure_through_the_client(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    unknown = _call(
        engine,
        "describe",
        {"structure": "Nope", "field": "b", "game_version": "rebellion-1.98"},
    )

    assert unknown == {"found": False, "help": None}


def test_get_config_without_any_configuration(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "empty"
    project.mkdir()

    report = _call(engine, "get_config", {"path": str(project)})

    assert report["project_files"] == []
    assert not Path(report["user_file"]).exists()
    assert report["problems"] == []
    assert report["reference_roots_found"] == {}
    assert all(setting["source"] == "default" for setting in report["settings"])
    assert report["chain"] == []


def test_diagnostics_are_identical_to_the_engine(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    _write(tmp_path, "bad.foo", BAD_FOO)
    _write(tmp_path, "good.foo", "TXT\n")
    manifest = _write(tmp_path, "entity.manifest", "TXT2\nSinsArchiveVersion 194\nentityCount 0\n")
    _write(tmp_path, "GameInfo/ship.entity", "TXT\n")

    directory = _call(engine, "validate", {"path": str(tmp_path)})
    single = _call(engine, "validate", {"path": str(manifest)})

    expected_directory = {
        str(file): [diagnostic_to_dict(item) for item in found]
        for file, found in engine.validate_directory(tmp_path).items()
    }
    assert directory["files"] == expected_directory
    assert any(directory["files"].values())
    assert single["files"] == {
        str(manifest): [diagnostic_to_dict(item) for item in engine.validate_file(manifest)]
    }


def test_tools_leave_stdout_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    file = _write(tmp_path, "a.foo", BAD_FOO)
    capsys.readouterr()

    tools = _tools(engine)
    tools["validate"](str(file))
    tools["validate"](str(tmp_path))
    tools["get_config"](str(tmp_path))
    _call(engine, "diagnostic_codes", {})

    assert capsys.readouterr().out == ""


def test_get_config_lists_audit_status_and_unverified_tokens(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    result = _call(engine, "get_config", {"path": str(tmp_path)})

    by_id = {item["id"]: item for item in result["game_versions"]}
    assert [item["id"] for item in result["game_versions"]] == [
        "vanilla",
        "entrenchment",
        "diplomacy",
        "rebellion-185",
        "rebellion-193",
        "rebellion-194",
        "rebellion-1.98",
    ]
    assert by_id["rebellion-1.98"]["audit_status"] == "audited"
    assert by_id["rebellion-1.98"]["label"] == "audited"
    assert by_id["rebellion-194"]["audit_status"] == "unaudited"
    assert by_id["vanilla"]["label"] == "unaudited, best-effort"
    assert result["unverified_tokens"] == list(unverified_tokens())


def test_manifest_sync_reports_lower_layer_advisories_without_editing_them(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    base = tmp_path / "base"
    overlay = tmp_path / "overlay"
    manifest = _write(
        base, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "reserved.entity"\n'
    )
    _write(overlay, "GameInfo/extra.entity", "TXT\n")
    _write(overlay, "soase.json", json.dumps({"layers": [str(base)]}))
    before = manifest.read_bytes()

    for write in (False, True):
        result = _call(engine, "manifest_sync", {"path": str(overlay), "write": write})

        assert result["edits"] == []
        assert result["advisories"] == [
            {"manifest": str(manifest), "layer": "base", "names": ["extra.entity"]}
        ]
        assert "extra.entity" in result["diff"]
        assert manifest.read_bytes() == before


def test_configure_warns_about_a_reference_root_without_game_data_or_directory(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "notes").mkdir()
    (tmp_path / "game" / "gameinfo").mkdir(parents=True)

    plain = _call(engine, "configure", {"reference_root": "../plain", "path": str(project)})
    game = _call(
        engine, "configure", {"reference_root": "../game", "path": str(project), "overwrite": True}
    )
    absent = _call(
        engine,
        "configure",
        {"reference_root": "../absent", "path": str(project), "overwrite": True},
    )

    assert plain["config"]["reference_roots_found"] == {"rebellion-1.98": True}
    assert plain["warnings"] == [
        {
            "code": C02.code,
            "message": (
                f"Reference Root does not look like a game data directory: {tmp_path / 'plain'}"
            ),
            "path": str(tmp_path / "plain"),
        }
    ]
    assert game["warnings"] == []
    assert absent["config"]["reference_roots_found"] == {"rebellion-1.98": False}
    assert [w["message"] for w in absent["warnings"]] == [
        f"Reference Root does not exist: {tmp_path / 'absent'}"
    ]
    saved = json.loads((project / "soase.json").read_text(encoding="utf-8"))
    assert saved["referenceRoots"] == {"rebellion-1.98": "../absent"}


def test_configure_warns_when_the_reference_root_holds_no_game_data(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    project = tmp_path / "mod"
    project.mkdir()
    (tmp_path / "plain").mkdir()

    result = _call(engine, "configure", {"path": str(project), "reference_root": "../plain"})
    quiet = _call(engine, "configure", {"path": str(project), "language": "en"})

    assert [w["code"] for w in result["warnings"]] == [C02.code]
    assert result["warnings"][0]["path"] == str(tmp_path / "plain")
    assert "does not look like a game data directory" in result["warnings"][0]["message"]
    assert "referenceRoots.rebellion-1.98" in result["set"]
    assert [layer["status"] for layer in result["config"]["chain"] if layer["kind"] == "game"] == [
        "unusable"
    ]
    assert quiet["warnings"] == []


_TIER_2_STANDARD = (
    "BaseUpgradeTime 50.000000\nPerLevelUpgradeTime 5.000000\n"
    "BaseCost\n\tcredits 800.000000\n\tmetal 100.000000\n\tcrystal 175.000000\n"
    "PerLevelCostIncrease\n\tcredits 100.000000\n\tmetal 25.000000\n\tcrystal 25.000000\n"
)


def _research_subject(cost: str) -> str:
    return (
        'TXT2\nSinsArchiveVersion 194\nentityType "ResearchSubject"\n'
        f"MinimumArtifactLevel -1\n{cost}Tier 2\nMaxNumResearchLevels 1\n"
    )


def test_research_standardize_is_dry_run_by_default_and_writes_with_backups(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    off = _TIER_2_STANDARD.replace("credits 800.000000", "credits 1.000000")
    file = _write(tmp_path, "GameInfo/RESEARCHSUBJECT_A.entity", _research_subject(off))
    before = file.read_text(encoding="utf-8")

    dry = _call(engine, "research_standardize", {"path": str(tmp_path)})

    assert dry["dry_run"] is True
    assert dry["backups"] == []
    assert dry["problems"] == []
    assert [(e["file"], e["key"], e["old"], e["new"]) for e in dry["edits"]] == [
        (str(file), "BaseCost.credits", "\tcredits 1.000000", "\tcredits 800.000000")
    ]
    assert dry["edits"][0]["line"] == before.split("\n").index("\tcredits 1.000000") + 1
    assert file.read_text(encoding="utf-8") == before

    written = _call(engine, "research_standardize", {"path": str(tmp_path), "write": True})

    assert written["dry_run"] is False
    assert written["edits"] == dry["edits"]
    assert written["backups"] == [{"file": str(file), "backup": str(file) + ".old"}]
    assert file.read_text(encoding="utf-8") == _research_subject(_TIER_2_STANDARD)
    assert Path(str(file) + ".old").read_text(encoding="utf-8") == before


def test_research_standardize_with_nothing_to_change(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    file = _write(tmp_path, "a.entity", _research_subject(_TIER_2_STANDARD))

    result = _call(engine, "research_standardize", {"path": str(tmp_path), "write": True})

    assert result["edits"] == []
    assert result["problems"] == []
    assert result["backups"] == []
    assert not Path(str(file) + ".old").exists()


def test_research_standardize_rejects_invalid_settings_and_writes_nothing(
    tmp_path: Path,
) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text(
        json.dumps({"research": {"tiers": {"2": {"baseCost": {"credits": -5}}}}}),
        encoding="utf-8",
    )
    off = _TIER_2_STANDARD.replace("credits 800.000000", "credits 1.000000")
    file = _write(tmp_path, "a.entity", _research_subject(off))
    before = file.read_text(encoding="utf-8")

    async def run() -> Any:
        async with Client(create_server(engine)) as client:
            return await client.call_tool(
                "research_standardize", {"path": str(tmp_path), "write": True}
            )

    result = asyncio.run(run())

    assert result.is_error
    assert "research.tiers.2.baseCost.credits" in result.content[0].text
    assert file.read_text(encoding="utf-8") == before
    assert not Path(str(file) + ".old").exists()


def test_research_standardize_ignores_invalid_unrelated_settings(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    (tmp_path / "soase.json").write_text(json.dumps({"numeric": 3}), encoding="utf-8")
    off = _TIER_2_STANDARD.replace("credits 800.000000", "credits 1.000000")
    _write(tmp_path, "a.entity", _research_subject(off))

    result = _call(engine, "research_standardize", {"path": str(tmp_path)})

    assert [e["key"] for e in result["edits"]] == ["BaseCost.credits"]
