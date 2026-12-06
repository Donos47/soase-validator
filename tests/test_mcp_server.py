"""Tests of the MCP server tools through the SDK in-memory client."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client
from tests.engine_helpers import make_engine, write_text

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
from soase_validator.engine.model import Diagnostic, Position, Range, Severity
from soase_validator.engine.registry import load_registry_from_texts, structure_to_json
from soase_validator.engine.versions import GameVersion, unverified_tokens
from soase_validator.mcp_server.app import create_server, diagnostic_to_dict
from soase_validator.reports import code_info_to_dict

BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "{name}"\n'
BAD_FOO = "TXT\nunknownKey 1\n"
REBELLION_198 = "rebellion-1.98"

_TIER_2_STANDARD = (
    "BaseUpgradeTime 50.000000\nPerLevelUpgradeTime 5.000000\n"
    "BaseCost\n\tcredits 800.000000\n\tmetal 100.000000\n\tcrystal 175.000000\n"
    "PerLevelCostIncrease\n\tcredits 100.000000\n\tmetal 25.000000\n\tcrystal 25.000000\n"
)


def _engine(tmp_path: Path) -> Engine:
    structures = [
        {
            "name": "Root",
            "extension": ".foo",
            "help": "Root help.",
            "children": [{"node": "field", "name": "b", "validation": "Brush", "help": "A b."}],
        }
    ]
    return make_engine(
        tmp_path,
        registry=load_registry_from_texts({"s.json": json.dumps({"structures": structures})}),
    )


def _raw(engine: Engine, tool: str, arguments: dict[str, Any]) -> Any:
    async def run() -> Any:
        async with Client(create_server(engine)) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def _call(engine: Engine, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = _raw(engine, tool, arguments)
    assert not result.is_error, result
    assert result.structured_content is not None
    return result.structured_content


def _error(engine: Engine, tool: str, arguments: dict[str, Any]) -> str:
    """Return the message of a tool call that must fail."""
    result = _raw(engine, tool, arguments)
    assert result.is_error, result
    return result.content[0].text


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _research_subject(cost: str) -> str:
    return (
        'TXT2\nSinsArchiveVersion 194\nentityType "ResearchSubject"\n'
        f"MinimumArtifactLevel -1\n{cost}Tier 2\nMaxNumResearchLevels 1\n"
    )


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    return _engine(tmp_path)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project directory with an empty ``soase.json``."""
    (tmp_path / "soase.json").write_text("{}", encoding="utf-8")
    return tmp_path


class TestServerSurface:
    def _list(self, engine: Engine) -> tuple[set[str], set[str], set[str]]:
        async def run() -> tuple[set[str], set[str], set[str]]:
            async with Client(create_server(engine)) as client:
                tools = {tool.name for tool in (await client.list_tools()).tools}
                resources = {str(item.uri) for item in (await client.list_resources()).resources}
                templates = {
                    item.uri_template
                    for item in (await client.list_resource_templates()).resource_templates
                }
                return tools, resources, templates

        return asyncio.run(run())

    def test_registers_the_documented_tools(self, engine: Engine) -> None:
        assert self._list(engine)[0] == {
            "validate",
            "diagnostic_codes",
            "describe",
            "get_config",
            "configure",
            "edit_layers",
            "manifest_sync",
            "research_standardize",
        }

    def test_registers_the_diagnostic_codes_resource_and_definition_template(
        self, engine: Engine
    ) -> None:
        _, resources, templates = self._list(engine)

        assert resources == {"soase://diagnostic-codes"}
        assert templates == {"soase://definitions/{structure}"}

    @staticmethod
    def _annotations(engine: Engine) -> dict[str, Any]:
        async def run() -> dict[str, Any]:
            async with Client(create_server(engine)) as client:
                return {tool.name: tool.annotations for tool in (await client.list_tools()).tools}

        return asyncio.run(run())

    @pytest.mark.parametrize("name", ["diagnostic_codes", "describe", "get_config"])
    def test_lookup_tools_are_read_only_and_idempotent(self, engine: Engine, name: str) -> None:
        hints = self._annotations(engine)[name]

        assert hints.read_only_hint is True
        assert hints.idempotent_hint is True
        assert hints.open_world_hint is False

    def test_validate_is_non_destructive_because_it_only_writes_reports(
        self, engine: Engine
    ) -> None:
        hints = self._annotations(engine)["validate"]

        assert hints.read_only_hint is False
        assert hints.destructive_hint is False
        assert hints.idempotent_hint is True
        assert hints.open_world_hint is False

    @pytest.mark.parametrize(
        ("name", "idempotent"),
        [
            ("configure", True),
            ("edit_layers", False),
            ("manifest_sync", True),
            ("research_standardize", True),
        ],
    )
    def test_writing_tools_are_marked_destructive(
        self, engine: Engine, name: str, idempotent: bool
    ) -> None:
        hints = self._annotations(engine)[name]

        assert hints.read_only_hint is False
        assert hints.destructive_hint is True
        assert hints.idempotent_hint is idempotent
        assert hints.open_world_hint is False


class TestInitialize:
    @staticmethod
    def _handshake(engine: Engine) -> tuple[str, str]:
        async def run() -> tuple[str, str]:
            async with Client(create_server(engine)) as client:
                assert client.instructions is not None
                return client.instructions, client.server_info.version

        return asyncio.run(run())

    def test_reports_the_package_version(self, engine: Engine) -> None:
        assert self._handshake(engine)[1] == __version__

    def test_instructions_define_the_glossary_terms(self, engine: Engine) -> None:
        instructions = self._handshake(engine)[0]

        missing = [
            term
            for term in ("Layer", "Chain", "Reference Root", "Mod Root")
            if term not in instructions
        ]
        assert missing == []

    def test_instructions_describe_every_severity(self, engine: Engine) -> None:
        instructions = self._handshake(engine)[0]

        missing = [
            severity.value
            for severity in Severity
            if f"- {severity.value}: {SEVERITY_DESCRIPTIONS[severity]}" not in instructions
        ]
        assert missing == []

    def test_instructions_order_the_workflow_tools(self, engine: Engine) -> None:
        instructions = self._handshake(engine)[0]

        workflow = instructions[instructions.index("Workflow:") :]
        order = [workflow.index(name) for name in ("get_config", "validate", "diagnostic_codes")]
        assert order == sorted(order)
        assert workflow.index("diagnostic_codes") < workflow.index("describe")


class TestValidate:
    def test_file_findings_use_one_based_positions(self, engine: Engine, project: Path) -> None:
        file = write_text(project, "a.foo", BAD_FOO)
        expected = engine.validate_file(file)[0]

        result = _call(engine, "validate", {"path": str(file)})

        assert list(result["files"]) == [str(file)]
        first = result["files"][str(file)][0]
        assert set(first) >= {"file", "line", "column", "severity", "code", "message"}
        assert first["code"] == expected.code
        assert first["line"] == expected.range.start.line + 1
        assert first["column"] == expected.range.start.col + 1
        assert first["severity"] == expected.severity.value

    def test_summary_counts_findings_by_severity(self, engine: Engine, project: Path) -> None:
        file = write_text(project, "a.foo", BAD_FOO)

        result = _call(engine, "validate", {"path": str(file)})

        assert result["summary"] == {"error": 1, "warning": 0, "info": 0}

    def test_codes_legend_describes_each_reported_code_without_repeating_it(
        self, engine: Engine, project: Path
    ) -> None:
        file = write_text(project, "a.foo", BAD_FOO)

        result = _call(engine, "validate", {"path": str(file)})

        assert list(result["codes"]) == [V02.code]
        legend = result["codes"][V02.code]
        assert legend["severity"] == V02.severity.value
        assert legend["title"] == V02.title
        assert legend["explanation"] == V02.explanation
        assert "code" not in legend

    def test_clean_file_has_no_findings_summary_or_codes(
        self, engine: Engine, project: Path
    ) -> None:
        file = write_text(project, "a.foo", "TXT\n")

        result = _call(engine, "validate", {"path": str(file)})

        assert result["files"] == {str(file): []}
        assert result["summary"] == {"error": 0, "warning": 0, "info": 0}
        assert result["codes"] == {}

    def test_supplied_text_is_validated_instead_of_the_file(
        self, engine: Engine, project: Path
    ) -> None:
        file = write_text(project, "a.foo", "TXT\n")

        result = _call(engine, "validate", {"path": str(file), "text": BAD_FOO})

        assert [item["code"] for item in result["files"][str(file)]] == [V02.code]

    def test_directory_findings_are_grouped_by_file(self, engine: Engine, project: Path) -> None:
        bad = write_text(project, "bad.foo", BAD_FOO)
        good = write_text(project, "good.foo", "TXT\n")

        result = _call(engine, "validate", {"path": str(project)})

        assert result["files"][str(good)] == []
        assert [item["code"] for item in result["files"][str(bad)]] == [V02.code]
        assert result["summary"]["error"] == 1

    def test_findings_equal_the_engines_for_a_directory_and_a_manifest_file(
        self, engine: Engine, project: Path
    ) -> None:
        write_text(project, "bad.foo", BAD_FOO)
        manifest = write_text(
            project, "entity.manifest", "TXT2\nSinsArchiveVersion 194\nentityCount 0\n"
        )
        write_text(project, "GameInfo/ship.entity", "TXT\n")

        directory = _call(engine, "validate", {"path": str(project)})
        single = _call(engine, "validate", {"path": str(manifest)})

        assert directory["files"] == {
            str(file): [diagnostic_to_dict(item) for item in found]
            for file, found in engine.validate_directory(project).items()
        }
        assert any(directory["files"].values())
        assert single["files"] == {
            str(manifest): [diagnostic_to_dict(item) for item in engine.validate_file(manifest)]
        }

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            pytest.param(
                lambda root, file: {"path": str(root), "text": "TXT\n"},
                "text cannot be used with a directory",
                id="text-for-a-directory",
            ),
            pytest.param(
                lambda root, file: {"path": str(file), "min_severity": "fatal"},
                "min_severity must be one of",
                id="unknown-min-severity",
            ),
        ],
    )
    def test_rejects_bad_requests(
        self,
        engine: Engine,
        project: Path,
        arguments: Callable[[Path, Path], dict[str, Any]],
        message: str,
    ) -> None:
        file = write_text(project, "a.foo", "TXT\n")

        assert message in _error(engine, "validate", arguments(project, file))


class TestValidateMinSeverity:
    @pytest.fixture
    def outside(self, tmp_path: Path) -> Path:
        """A file outside every mod root, which yields one warning only."""
        return write_text(tmp_path / "loose", "a.foo", BAD_FOO)

    def test_unfiltered_run_reports_the_outside_warning(
        self, engine: Engine, outside: Path
    ) -> None:
        result = _call(engine, "validate", {"path": str(outside)})

        assert [item["code"] for item in result["files"][str(outside)]] == [C05.code]
        assert result["summary"] == {"error": 0, "warning": 1, "info": 0}

    def test_a_higher_minimum_removes_findings_summary_and_codes(
        self, engine: Engine, outside: Path
    ) -> None:
        result = _call(engine, "validate", {"path": str(outside), "min_severity": "error"})

        assert result["files"] == {str(outside): []}
        assert result["summary"] == {"error": 0, "warning": 0, "info": 0}
        assert result["codes"] == {}

    def test_a_lower_minimum_keeps_everything(self, engine: Engine, outside: Path) -> None:
        everything = _call(engine, "validate", {"path": str(outside)})

        info = _call(engine, "validate", {"path": str(outside), "min_severity": "info"})

        assert info == everything

    def test_the_written_report_is_filtered_too(
        self, engine: Engine, outside: Path, tmp_path: Path
    ) -> None:
        report = tmp_path / "report.json"

        result = _call(
            engine,
            "validate",
            {"path": str(outside), "min_severity": "error", "output_path": str(report)},
        )

        assert result["files_validated"] == 0
        assert _read_json(report)["files"] == {}


class TestValidateManifests:
    @pytest.fixture
    def listed(self, project: Path) -> dict[str, Path]:
        """A manifest with a duplicate, a missing and an unlisted entity."""
        manifest = write_text(
            project,
            "entity.manifest",
            'TXT\nentityNameCount 5\nentityName "a.entity"\nentityName "a.entity"\n'
            'entityName "gone.entity"\n',
        )
        write_text(project, "GameInfo/a.entity", "TXT\n")
        unlisted = write_text(project, "GameInfo/b.entity", "TXT\n")
        return {"manifest": manifest, "unlisted": unlisted}

    @staticmethod
    def _codes(result: dict[str, Any], file: Path) -> set[str]:
        return {item["code"] for item in result["files"][str(file)]}

    def test_directory_reports_manifest_findings_on_the_manifest(
        self, engine: Engine, project: Path, listed: dict[str, Path]
    ) -> None:
        result = _call(engine, "validate", {"path": str(project)})

        assert self._codes(result, listed["manifest"]) == {M02.code, M03.code, M04.code}

    def test_directory_reports_unlisted_files(
        self, engine: Engine, project: Path, listed: dict[str, Path]
    ) -> None:
        result = _call(engine, "validate", {"path": str(project)})

        assert M01.code in self._codes(result, listed["unlisted"])

    def test_a_manifest_file_alone_reports_the_same_findings(
        self, engine: Engine, project: Path, listed: dict[str, Path]
    ) -> None:
        result = _call(engine, "validate", {"path": str(listed["manifest"])})

        assert list(result["files"]) == [str(listed["manifest"])]
        assert self._codes(result, listed["manifest"]) == {M02.code, M03.code, M04.code}
        assert set(result["codes"]) == {M02.code, M03.code, M04.code}

    def test_a_mod_file_alone_reports_that_it_is_unlisted(
        self, engine: Engine, project: Path, listed: dict[str, Path]
    ) -> None:
        result = _call(engine, "validate", {"path": str(listed["unlisted"])})

        assert M01.code in self._codes(result, listed["unlisted"])


class TestDescribe:
    def test_a_field_returns_its_help(self, engine: Engine) -> None:
        result = _call(
            engine,
            "describe",
            {"structure": "Root", "field": "b", "game_version": REBELLION_198},
        )

        assert result["found"] is True
        assert result["help"]["help"] == "A b."

    @pytest.mark.parametrize(
        ("structure", "field"), [("Root", "zz"), ("Nope", "b")], ids=["field", "structure"]
    )
    def test_an_unknown_field_or_structure_is_reported_as_not_found(
        self, engine: Engine, structure: str, field: str
    ) -> None:
        result = _call(
            engine,
            "describe",
            {"structure": structure, "field": field, "game_version": REBELLION_198},
        )

        assert result == {"found": False, "help": None}

    def test_a_structure_returns_its_definition(self, engine: Engine) -> None:
        result = _call(engine, "describe", {"structure": "Root"})

        assert result["structure"] == "Root"
        assert result["definition"] == engine.structure_definition("Root")

    def test_without_a_structure_it_lists_the_entity_types(self, engine: Engine) -> None:
        result = _call(engine, "describe", {"game_version": REBELLION_198})

        assert result == {
            "game_version": REBELLION_198,
            "entity_types": engine.entity_types(GameVersion.REBELLION_198),
        }

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            ({"field": "b"}, "field requires structure"),
            ({"structure": "Nope"}, "unknown structure 'Nope'"),
            ({"game_version": "x"}, "unknown game version 'x'"),
            (
                {"structure": "Root", "field": "b", "game_version": "x"},
                "unknown game version 'x'",
            ),
        ],
    )
    def test_rejects_bad_requests(
        self, engine: Engine, arguments: dict[str, Any], message: str
    ) -> None:
        assert message in _error(engine, "describe", arguments)


class TestDiagnosticCodes:
    def test_lists_every_code_in_catalogue_order(self, engine: Engine) -> None:
        result = _call(engine, "diagnostic_codes", {})

        assert [item["code"] for item in result["codes"]] == [info.code for info in ALL_CODES]
        assert result["unknown"] == []

    def test_filter_is_case_insensitive_and_deduplicated(self, engine: Engine) -> None:
        result = _call(engine, "diagnostic_codes", {"codes": [V02.code.lower(), V02.code]})

        assert result["codes"] == [code_info_to_dict(V02)]

    def test_unknown_codes_are_reported_in_upper_case(self, engine: Engine) -> None:
        result = _call(engine, "diagnostic_codes", {"codes": ["nope99"]})

        assert result["codes"] == []
        assert result["unknown"] == ["NOPE99"]

    def test_resource_lists_severities_and_codes(self, engine: Engine) -> None:
        async def run() -> Any:
            async with Client(create_server(engine)) as client:
                return await client.read_resource("soase://diagnostic-codes")

        data = json.loads(asyncio.run(run()).contents[0].text)

        assert data["severities"] == {
            severity.value: SEVERITY_DESCRIPTIONS[severity] for severity in Severity
        }
        assert [item["code"] for item in data["codes"]] == [info.code for info in ALL_CODES]


class TestDefinitionResource:
    @staticmethod
    def _read(engine: Engine, structure: str) -> Any:
        async def run() -> Any:
            async with Client(create_server(engine)) as client:
                return await client.read_resource(f"soase://definitions/{structure}")

        return asyncio.run(run())

    def test_returns_the_structure_definition(self, engine: Engine) -> None:
        data = json.loads(self._read(engine, "Root").contents[0].text)

        assert data["name"] == "Root"
        assert data["children"][0]["name"] == "b"

    def test_an_unknown_structure_is_an_error(self, engine: Engine) -> None:
        with pytest.raises(ExceptionGroup):
            self._read(engine, "Nope")


class TestManifestSync:
    @pytest.fixture
    def stale(self, project: Path) -> Path:
        """A project whose manifest lacks the files it contains."""
        manifest = write_text(
            project, "entity.manifest", "TXT2\nSinsArchiveVersion 194\nentityCount 0\n"
        )
        write_text(project, "GameInfo/x.brushes", BRUSHES.format(name="a"))
        write_text(project, "GameInfo/ship.entity", "TXT\n")
        return manifest

    def test_is_a_dry_run_by_default(self, engine: Engine, project: Path, stale: Path) -> None:
        result = _call(engine, "manifest_sync", {"path": str(project)})

        assert result["dry_run"] is True
        assert result["backups"] == []

    def test_a_dry_run_leaves_the_manifest_unchanged(
        self, engine: Engine, project: Path, stale: Path
    ) -> None:
        before = stale.read_bytes()

        _call(engine, "manifest_sync", {"path": str(project)})

        assert stale.read_bytes() == before

    def test_write_edits_the_manifest_and_backs_up_each_edited_file(
        self, engine: Engine, project: Path, stale: Path
    ) -> None:
        result = _call(engine, "manifest_sync", {"path": str(project), "write": True})

        assert result["dry_run"] is False
        assert result["edits"]
        assert len(result["backups"]) == len(result["edits"])

    @pytest.mark.parametrize("write", [False, True])
    def test_lower_layer_manifests_get_advisories_and_are_never_edited(
        self, engine: Engine, tmp_path: Path, write: bool
    ) -> None:
        base = tmp_path / "base"
        overlay = tmp_path / "overlay"
        manifest = write_text(
            base, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "reserved.entity"\n'
        )
        write_text(overlay, "GameInfo/extra.entity", "TXT\n")
        write_text(overlay, "soase.json", json.dumps({"layers": [str(base)]}))
        before = manifest.read_bytes()

        result = _call(engine, "manifest_sync", {"path": str(overlay), "write": write})

        assert result["edits"] == []
        assert result["advisories"] == [
            {"manifest": str(manifest), "layer": "base", "names": ["extra.entity"]}
        ]
        assert "extra.entity" in result["diff"]
        assert manifest.read_bytes() == before


class TestGetConfig:
    def test_without_any_configuration_reports_defaults(
        self, engine: Engine, tmp_path: Path
    ) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()

        report = _call(engine, "get_config", {"path": str(empty)})

        assert report["project_files"] == []
        assert not Path(report["user_file"]).exists()
        assert report["problems"] == []
        assert report["reference_roots_found"] == {}
        assert all(setting["source"] == "default" for setting in report["settings"])
        assert report["chain"] == []

    def test_lists_the_game_versions_oldest_first(self, engine: Engine, tmp_path: Path) -> None:
        result = _call(engine, "get_config", {"path": str(tmp_path)})

        assert [item["id"] for item in result["game_versions"]] == [
            "vanilla",
            "entrenchment",
            "diplomacy",
            "rebellion-185",
            "rebellion-193",
            "rebellion-194",
            REBELLION_198,
        ]

    def test_marks_only_rebellion_198_as_audited(self, engine: Engine, tmp_path: Path) -> None:
        result = _call(engine, "get_config", {"path": str(tmp_path)})

        by_id = {item["id"]: item for item in result["game_versions"]}
        assert by_id[REBELLION_198]["audit_status"] == "audited"
        assert by_id[REBELLION_198]["label"] == "audited"
        assert by_id["rebellion-194"]["audit_status"] == "unaudited"
        assert by_id["vanilla"]["label"] == "unaudited, best-effort"

    def test_lists_the_unverified_tokens(self, engine: Engine, tmp_path: Path) -> None:
        result = _call(engine, "get_config", {"path": str(tmp_path)})

        assert result["unverified_tokens"] == list(unverified_tokens())


class TestConfigure:
    @pytest.fixture
    def mod(self, tmp_path: Path) -> Path:
        """An empty project directory next to an empty ``base`` directory."""
        (tmp_path / "base").mkdir()
        mod = tmp_path / "mod"
        mod.mkdir()
        return mod

    def test_writes_the_reference_root_to_the_project_file(self, engine: Engine, mod: Path) -> None:
        result = _call(engine, "configure", {"reference_root": "../base", "path": str(mod)})

        assert Path(result["file"]) == mod / "soase.json"
        assert result["user_file"] is None
        assert _read_json(mod / "soase.json") == {"referenceRoots": {REBELLION_198: "../base"}}

    def test_get_config_attributes_the_reference_root_to_the_project_file(
        self, engine: Engine, mod: Path
    ) -> None:
        _call(engine, "configure", {"reference_root": "../base", "path": str(mod)})

        report = _call(engine, "get_config", {"path": str(mod)})

        setting = next(
            s for s in report["settings"] if s["name"] == f"referenceRoots.{REBELLION_198}"
        )
        assert setting["source"] == "project"
        assert setting["source_file"] == str(mod / "soase.json")
        assert report["reference_roots_found"] == {REBELLION_198: True}

    def test_get_config_chain_starts_with_the_found_game_layer(
        self, engine: Engine, mod: Path
    ) -> None:
        _call(engine, "configure", {"reference_root": "../base", "path": str(mod)})

        report = _call(engine, "get_config", {"path": str(mod)})

        assert report["chain"][0]["kind"] == "game"
        assert all(layer["found"] for layer in report["chain"])

    def test_creates_the_project_file_with_every_supplied_value(
        self, engine: Engine, mod: Path
    ) -> None:
        result = _call(
            engine,
            "configure",
            {
                "path": str(mod),
                "game_version": REBELLION_198,
                "reference_root": "../base",
                "layers": ["parent"],
                "language": "de",
            },
        )

        assert result["created"] is True
        assert result["file"] == str(mod / "soase.json")
        assert set(result["set"]) == {
            "gameVersion",
            "language",
            "layers",
            f"referenceRoots.{REBELLION_198}",
        }
        assert result["skipped"] == []
        saved = _read_json(mod / "soase.json")
        assert saved["language"] == "de"
        assert saved["layers"] == ["parent"]

    def test_reports_the_effective_config_with_a_missing_layer(
        self, engine: Engine, mod: Path
    ) -> None:
        result = _call(
            engine,
            "configure",
            {"path": str(mod), "reference_root": "../base", "layers": ["parent"]},
        )

        config = result["config"]
        assert config["reference_roots_found"] == {REBELLION_198: True}
        assert [layer["found"] for layer in config["chain"] if layer["name"] == "parent"] == [False]

    def test_reports_the_user_default_reference_root_without_copying_it(
        self, engine: Engine, mod: Path, tmp_path: Path
    ) -> None:
        default = tmp_path / "game"
        engine.set_reference_root(mod, GameVersion.REBELLION_198, str(default), user=True)

        result = _call(engine, "configure", {"path": str(mod), "language": "en"})

        assert result["default_reference_root"] == str(default)
        assert _read_json(mod / "soase.json") == {"language": "en"}

    def test_uses_the_working_directory_when_no_path_is_given(
        self, engine: Engine, mod: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(mod)

        result = _call(engine, "configure", {"language": "en"})

        assert result["file"] == str(mod / "soase.json")
        assert result["set"] == ["language"]

    @pytest.fixture
    def conflicting(self, mod: Path) -> dict[str, Any]:
        """A project file whose language differs from the requested one."""
        file = mod / "soase.json"
        file.write_text(json.dumps({"language": "fr", "disabledCodes": [V02.code]}), "utf-8")
        return {"path": str(mod), "language": "de", "layers": ["a"]}

    def test_skips_a_conflicting_value_but_sets_the_others(
        self, engine: Engine, mod: Path, conflicting: dict[str, Any]
    ) -> None:
        result = _call(engine, "configure", conflicting)

        assert result["created"] is False
        assert result["skipped"] == ["language"]
        assert result["set"] == ["layers"]

    def test_overwrite_replaces_the_conflict_and_keeps_other_keys(
        self, engine: Engine, mod: Path, conflicting: dict[str, Any]
    ) -> None:
        _call(engine, "configure", conflicting)

        result = _call(engine, "configure", {**conflicting, "overwrite": True})

        assert result["set"] == ["language"]
        assert result["unchanged"] == ["layers"]
        saved = _read_json(mod / "soase.json")
        assert saved["language"] == "de"
        assert saved["disabledCodes"] == [V02.code]

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            ({"game_version": "nope"}, "unknown game version 'nope'"),
            ({"language": "../x"}, "language must be a localization folder name"),
            ({"reference_root": " "}, "reference root is empty"),
        ],
    )
    def test_rejected_input_writes_nothing(
        self, engine: Engine, tmp_path: Path, arguments: dict[str, Any], message: str
    ) -> None:
        assert message in _error(engine, "configure", {"path": str(tmp_path), **arguments})
        assert not (tmp_path / "soase.json").exists()


class TestConfigureReferenceRootWarnings:
    @pytest.fixture
    def mod(self, tmp_path: Path) -> Path:
        mod = tmp_path / "mod"
        mod.mkdir()
        return mod

    def test_a_root_without_game_data_gets_a_warning(
        self, engine: Engine, mod: Path, tmp_path: Path
    ) -> None:
        (tmp_path / "plain" / "notes").mkdir(parents=True)

        result = _call(engine, "configure", {"reference_root": "../plain", "path": str(mod)})

        assert result["warnings"] == [
            {
                "code": C02.code,
                "message": (
                    f"Reference Root does not look like a game data directory: {tmp_path / 'plain'}"
                ),
                "path": str(tmp_path / "plain"),
            }
        ]

    def test_a_call_without_a_reference_root_gets_no_warning(
        self, engine: Engine, mod: Path
    ) -> None:
        result = _call(engine, "configure", {"path": str(mod), "language": "en"})

        assert result["warnings"] == []


class TestConfigureUser:
    @pytest.fixture
    def options(self, tmp_path: Path) -> dict[str, Any]:
        return {"reference_root": str(tmp_path / "absent"), "path": str(tmp_path), "user": True}

    def test_writes_the_default_reference_root_to_the_user_file_only(
        self, engine: Engine, options: dict[str, Any], tmp_path: Path
    ) -> None:
        result = _call(engine, "configure", options)

        assert result["file"] is None
        assert Path(result["user_file"]) == engine.user_config_file
        assert result["set"] == [f"defaultReferenceRoots.{REBELLION_198}"]
        assert not (tmp_path / "soase.json").exists()


class TestEditLayers:
    @pytest.fixture
    def layered(self, engine: Engine, project: Path) -> dict[str, Any]:
        """A project with the directories a, b and c configured as layers."""
        for name in ("a", "b", "c"):
            (project / name).mkdir()
        base = {"path": str(project)}
        _call(engine, "edit_layers", {"action": "add", "layers": ["a", "b", "c"], **base})
        return base

    def test_add_appends_layers_in_order_and_resolves_them(
        self, engine: Engine, project: Path
    ) -> None:
        for name in ("a", "b", "c"):
            (project / name).mkdir()

        result = _call(
            engine,
            "edit_layers",
            {"action": "add", "layers": ["a", "b", "c"], "path": str(project)},
        )

        assert result["layers"] == ["a", "b", "c"]
        names = [layer["name"] for layer in result["chain"]]
        assert names.index("a") < names.index("b") < names.index("c")
        assert all(layer["found"] for layer in result["chain"])

    def test_move_places_a_layer_at_the_index(
        self, engine: Engine, layered: dict[str, Any]
    ) -> None:
        result = _call(
            engine, "edit_layers", {"action": "move", "layers": ["c"], "index": 0, **layered}
        )

        assert result["layers"] == ["c", "a", "b"]

    def test_reorder_applies_the_given_order(self, engine: Engine, layered: dict[str, Any]) -> None:
        result = _call(
            engine, "edit_layers", {"action": "reorder", "layers": ["b", "c", "a"], **layered}
        )

        assert result["layers"] == ["b", "c", "a"]

    def test_remove_drops_the_layer_from_the_project_file(
        self, engine: Engine, project: Path, layered: dict[str, Any]
    ) -> None:
        result = _call(engine, "edit_layers", {"action": "remove", "layers": ["c"], **layered})

        assert result["layers"] == ["a", "b"]
        assert _read_json(project / "soase.json")["layers"] == ["a", "b"]

    def test_add_reports_a_layer_directory_that_does_not_exist(
        self, engine: Engine, project: Path
    ) -> None:
        result = _call(
            engine,
            "edit_layers",
            {"action": "add", "layers": ["gone"], "path": str(project)},
        )

        assert [layer["found"] for layer in result["chain"] if layer["name"] == "gone"] == [False]

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            (
                {"action": "reorder", "layers": ["x"]},
                "layers must list exactly the entries already configured",
            ),
            ({"action": "remove", "layers": ["nope"]}, "layers not configured: nope"),
            ({"action": "move", "layers": ["gone"]}, "move needs exactly one layer and an index"),
            ({"action": "swap", "layers": ["gone"]}, "unknown action 'swap'"),
        ],
    )
    def test_rejects_bad_requests(
        self, engine: Engine, project: Path, arguments: dict[str, Any], message: str
    ) -> None:
        assert message in _error(engine, "edit_layers", {**arguments, "path": str(project)})


class TestResearchStandardize:
    @pytest.fixture
    def off_standard(self, project: Path) -> Path:
        """A research subject whose base credits differ from the standard."""
        off = _TIER_2_STANDARD.replace("credits 800.000000", "credits 1.000000")
        return write_text(project, "GameInfo/RESEARCHSUBJECT_A.entity", _research_subject(off))

    def test_dry_run_is_the_default_and_lists_the_edits(
        self, engine: Engine, project: Path, off_standard: Path
    ) -> None:
        before = off_standard.read_text(encoding="utf-8")

        result = _call(engine, "research_standardize", {"path": str(project)})

        assert result["dry_run"] is True
        assert result["backups"] == []
        assert result["problems"] == []
        assert [(e["file"], e["key"], e["old"], e["new"]) for e in result["edits"]] == [
            (str(off_standard), "BaseCost.credits", "\tcredits 1.000000", "\tcredits 800.000000")
        ]
        assert result["edits"][0]["line"] == before.split("\n").index("\tcredits 1.000000") + 1

    def test_dry_run_leaves_the_file_unchanged(
        self, engine: Engine, project: Path, off_standard: Path
    ) -> None:
        before = off_standard.read_bytes()

        _call(engine, "research_standardize", {"path": str(project)})

        assert off_standard.read_bytes() == before

    def test_write_applies_the_standard_costs_and_reports_the_backup(
        self, engine: Engine, project: Path, off_standard: Path
    ) -> None:
        result = _call(engine, "research_standardize", {"path": str(project), "write": True})

        assert result["dry_run"] is False
        assert result["backups"] == [{"file": str(off_standard), "backup": f"{off_standard}.old"}]
        assert off_standard.read_text(encoding="utf-8") == _research_subject(_TIER_2_STANDARD)

    def test_write_keeps_the_original_in_the_backup(
        self, engine: Engine, project: Path, off_standard: Path
    ) -> None:
        before = off_standard.read_bytes()

        _call(engine, "research_standardize", {"path": str(project), "write": True})

        assert Path(f"{off_standard}.old").read_bytes() == before

    def test_standard_costs_need_no_edits_and_no_backup(
        self, engine: Engine, project: Path
    ) -> None:
        file = write_text(project, "a.entity", _research_subject(_TIER_2_STANDARD))

        result = _call(engine, "research_standardize", {"path": str(project), "write": True})

        assert (result["edits"], result["problems"], result["backups"]) == ([], [], [])
        assert not Path(f"{file}.old").exists()

    def test_invalid_research_settings_fail_the_call_and_write_nothing(
        self, engine: Engine, project: Path, off_standard: Path
    ) -> None:
        (project / "soase.json").write_text(
            json.dumps({"research": {"tiers": {"2": {"baseCost": {"credits": -5}}}}}),
            encoding="utf-8",
        )
        before = off_standard.read_bytes()

        message = _error(engine, "research_standardize", {"path": str(project), "write": True})

        assert "research.tiers.2.baseCost.credits" in message
        assert off_standard.read_bytes() == before
        assert not Path(f"{off_standard}.old").exists()


class TestDiagnosticToDict:
    def test_converts_to_one_based_positions(self, tmp_path: Path) -> None:
        file = tmp_path / "a.foo"
        found = Diagnostic(
            file=file,
            range=Range(Position(0, 0), Position(2, 4)),
            severity=Severity.WARNING,
            code=V02.code,
            message="message",
        )

        result = diagnostic_to_dict(found)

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


class TestStructureToJson:
    @pytest.fixture
    def registry(self) -> Any:
        return load_registry_from_texts(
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

    def test_is_json_serializable_and_names_its_parts(self, registry: Any) -> None:
        data = structure_to_json(registry.structure("Root"))

        assert json.loads(json.dumps(data)) == data
        assert data["name"] == "Root"
        assert data["extension"] == ".foo"
        assert data["children"][0]["name"] == "b"

    def test_omits_unset_attributes(self, registry: Any) -> None:
        assert structure_to_json(registry.structure("Bare")) == {"name": "Bare", "children": []}


def test_tools_leave_stdout_clean(
    engine: Engine, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = write_text(project, "a.foo", BAD_FOO)
    capsys.readouterr()

    _call(engine, "validate", {"path": str(file)})
    _call(engine, "validate", {"path": str(project)})
    _call(engine, "get_config", {"path": str(project)})
    _call(engine, "diagnostic_codes", {})

    assert capsys.readouterr().out == ""
