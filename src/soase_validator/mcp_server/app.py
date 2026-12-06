"""MCP server for soase-validator.

The server translates between MCP tool arguments and results and the Engine
model types, and calls the Engine facade; it holds no validation logic. All
code that touches the MCP SDK lives in this module. stdout carries the stdio
transport, so logging goes to stderr only.

Diagnostics are returned as mappings with one-based ``line`` and ``column``
(and ``end_line`` and ``end_column``), because the Engine's zero-based
positions are an internal detail. Every tool signals failure by raising, which
the SDK returns as an error result.
"""

from __future__ import annotations

import functools
import json
import logging
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from soase_validator import __version__
from soase_validator.engine.chain import ChainProblem, Layer
from soase_validator.engine.config import EffectiveConfig
from soase_validator.engine.diagnostics import SEVERITY_DESCRIPTIONS
from soase_validator.engine.facade import Engine
from soase_validator.engine.manifests import SyncPlan, format_plan
from soase_validator.engine.model import Diagnostic, FieldHelp, Severity
from soase_validator.engine.research import ResearchPlan
from soase_validator.engine.versions import GameVersion, VersionListing, parse_game_version
from soase_validator.reports import (
    build_report,
    code_info_to_dict,
    diagnostic_to_dict,
    filter_min_severity,
    format_json,
    legend_to_dict,
    summary_to_dict,
    write_report,
)

SERVER_NAME = "soase-validator"
SERVER_VERSION = __version__

_LOG = logging.getLogger(__name__)

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
_VALIDATE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
_WRITES_IDEMPOTENT = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
)
_WRITES = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False
)


def _instructions() -> str:
    """Build the server instructions shown to the client at initialization.

    Returns:
        The text that explains the tool, its terms, the severities and the
        order in which to use the tools.
    """
    severities = "\n".join(
        f"- {severity.value}: {SEVERITY_DESCRIPTIONS[severity]}" for severity in Severity
    )
    return (
        "soase-validator validates Sins of a Solar Empire (Sins 1) mod files offline and "
        "never transmits mod content. Rebellion 1.98 is the audited Game Version; the others "
        "are unaudited and best-effort.\n\n"
        "Terms:\n"
        "- Layer: a directory that contributes files, either game data (a Reference Root) "
        "or a mod.\n"
        "- Chain: the ordered Layers from lowest (usually the base game) to highest (the "
        "Project). A higher Layer overrides a lower one.\n"
        "- Reference Root: the directory of the base game files for one Game Version, used to "
        "resolve references. It is optional; without one, a reference to a base game name is "
        "reported as unresolved.\n"
        "- Mod Root: a directory containing a mod's files.\n\n"
        f"Severities:\n{severities}\n\n"
        "Workflow: call get_config to see the Project, its Chain and its Game Versions, then "
        "validate. Use diagnostic_codes to learn what a code means and how to fix it, and "
        "describe to look up the fields of a structure and the valid entityType values."
    )


def _diagnostics_to_dicts(diagnostics: Iterable[Diagnostic]) -> list[dict[str, Any]]:
    """Convert Diagnostics, keeping their order.

    Args:
        diagnostics: The Engine Diagnostics.

    Returns:
        One mapping per Diagnostic.
    """
    return [diagnostic_to_dict(item) for item in diagnostics]


def field_help_to_dict(value: FieldHelp) -> dict[str, Any]:
    """Convert field help to its MCP form.

    Args:
        value: The Engine help.

    Returns:
        A mapping holding every attribute of the help.
    """
    return {
        "structure": value.structure,
        "field": value.field,
        "validation_type": value.validation_type,
        "required": value.required,
        "help": value.help,
        "version_gate": value.version_gate,
    }


def plan_to_dict(plan: SyncPlan) -> dict[str, Any]:
    """Convert a manifest sync plan to its MCP form.

    Args:
        plan: The plan.

    Returns:
        A mapping with the unified ``diff`` text, the per-manifest
        ``edits`` and the ``advisories`` for manifests of lower Layers.
    """
    return {
        "diff": format_plan(plan),
        "edits": [
            {
                "manifest": str(edit.manifest_path),
                "added": list(edit.added),
                "removed": list(edit.removed),
            }
            for edit in plan.edits
        ],
        "advisories": [
            {
                "manifest": str(advisory.manifest_path),
                "layer": advisory.layer_name,
                "names": list(advisory.names),
            }
            for advisory in plan.advisories
        ],
    }


def research_plan_to_dict(plan: ResearchPlan) -> dict[str, Any]:
    """Convert a research standardization plan to its MCP form.

    Args:
        plan: The plan.

    Returns:
        A mapping with the ``edits`` (``file``, one-based ``line``, ``key``,
        ``old`` and ``new``) and the ``problems`` that left files unplanned.
    """
    return {
        "edits": [
            {
                "file": str(edit.file),
                "line": edit.line + 1,
                "key": edit.key,
                "old": edit.old,
                "new": edit.new,
            }
            for edit in plan.edits
        ],
        "problems": list(plan.problems),
    }


def layer_to_dict(layer: Layer) -> dict[str, Any]:
    """Convert a Chain Layer to its MCP form.

    Args:
        layer: The Layer.

    Returns:
        A mapping with ``name``, ``path``, ``kind``, ``status`` and ``found``,
        which is false only for a missing directory.
    """
    return {
        "name": layer.name,
        "path": str(layer.path),
        "kind": layer.kind,
        "status": layer.status,
        "found": layer.status != "missing",
    }


def problem_to_dict(problem: ChainProblem) -> dict[str, Any]:
    """Convert a Chain problem to its MCP form.

    Args:
        problem: The problem.

    Returns:
        A mapping with ``code``, ``message`` and ``path``.
    """
    return {
        "code": problem.code,
        "message": problem.message,
        "path": None if problem.path is None else str(problem.path),
    }


def version_listing_to_dict(listing: VersionListing) -> dict[str, Any]:
    """Convert the Game Version listing to its MCP form.

    Args:
        listing: The Engine listing.

    Returns:
        A mapping with ``versions`` (``id``, ``name``, ``audit_status`` and
        ``label``) and ``unverified_tokens``.
    """
    return {
        "versions": [
            {
                "id": item.version.value,
                "name": item.name,
                "audit_status": item.audit_status,
                "label": item.label,
            }
            for item in listing.versions
        ],
        "unverified_tokens": list(listing.unverified_tokens),
    }


def effective_config_to_dict(
    report: EffectiveConfig, chain: Iterable[Layer], listing: VersionListing
) -> dict[str, Any]:
    """Convert the effective configuration to its MCP form.

    Args:
        report: The Engine report.
        chain: The resolved Chain, lowest Layer first.
        listing: The Game Version listing.

    Returns:
        A mapping with ``settings`` (name, value and source), the found
        status of each Reference Root, the configuration files involved,
        configuration ``problems``, the ``chain``, the ``game_versions``
        with their audit status and the ``unverified_tokens``.
    """
    versions = version_listing_to_dict(listing)
    return {
        "settings": [
            {
                "name": entry.name,
                "value": entry.value,
                "source": entry.source.kind.value,
                "source_file": None if entry.source.path is None else str(entry.source.path),
            }
            for entry in report.entries
        ],
        "reference_roots_found": dict(report.reference_roots_found),
        "project_files": [str(file) for file in report.project_files],
        "user_file": None if report.user_file is None else str(report.user_file),
        "problems": [
            {
                "setting": problem.setting,
                "message": problem.message,
                "file": None if problem.file is None else str(problem.file),
            }
            for problem in report.settings.problems
        ],
        "chain": [layer_to_dict(layer) for layer in chain],
        "game_versions": versions["versions"],
        "unverified_tokens": versions["unverified_tokens"],
    }


def _version_for(engine: Engine, game_version: str | None, path: str | None) -> GameVersion:
    """Choose the Game Version for a request.

    Args:
        engine: The Engine.
        game_version: An explicit version name, or None.
        path: A file or directory whose Project decides the version when no
            explicit version is given; the working directory when None.

    Returns:
        The Game Version.

    Raises:
        ValueError: If ``game_version`` is not a known version name.
    """
    if game_version is not None:
        parsed = parse_game_version(game_version)
        if parsed is None:
            raise ValueError(f"unknown game version '{game_version}'")
        return parsed
    return engine.resolve_settings(Path.cwd() if path is None else Path(path)).game_version


def _parse_min_severity(value: str | None) -> Severity | None:
    """Parse the ``min_severity`` argument.

    Args:
        value: ``error``, ``warning``, ``info`` or None.

    Returns:
        The severity, or None when no filter is requested.

    Raises:
        ValueError: If ``value`` is not a severity name.
    """
    if value is None:
        return None
    try:
        return Severity(value)
    except ValueError:
        names = ", ".join(severity.value for severity in Severity)
        raise ValueError(f"min_severity must be one of: {names}") from None


def _report_failures[**P](function: Callable[P, dict[str, Any]]) -> Callable[P, dict[str, Any]]:
    """Make the message of a rejected request reach the client.

    The SDK withholds the text of any exception other than ``ToolError`` and
    returns only the tool name, so a ``ValueError`` from invalid input is
    re-raised as a ``ToolError`` with the same message.

    Args:
        function: A tool function.

    Returns:
        The function with the same signature, raising ``ToolError`` for
        invalid input.
    """

    @functools.wraps(function)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> dict[str, Any]:
        try:
            return function(*args, **kwargs)
        except ValueError as error:
            raise ToolError(str(error)) from error

    return wrapper


def create_server(engine: Engine | None = None) -> MCPServer:
    """Build the MCP server.

    Args:
        engine: The Engine to call; a new one is created when omitted.

    Returns:
        The server with its tools and resources registered.
    """
    backend = Engine() if engine is None else engine
    server = MCPServer(SERVER_NAME, version=SERVER_VERSION, instructions=_instructions())

    def config_report(location: Path) -> dict[str, Any]:
        return effective_config_to_dict(
            backend.effective_config(location),
            backend.chain_layers(location),
            backend.version_listing(),
        )

    @server.tool(annotations=_VALIDATE)
    @_report_failures
    def validate(
        path: str,
        text: str | None = None,
        output_path: str | None = None,
        min_severity: str | None = None,
    ) -> dict[str, Any]:
        """Validate a mod file, a manifest or a directory and return its Diagnostics.

        A directory is validated recursively, every supported file below it.
        Anything else is validated as one file. The result holds ``files``
        (Diagnostics per file, with one-based positions), a ``summary`` of the
        counts per severity and ``codes``, an explanation of each code in the
        result. Call ``diagnostic_codes`` for the rest of the catalogue.

        Manifest coverage: a directory reports SOASE-M01 to SOASE-M04. A
        ``.manifest`` file reports SOASE-M02 to SOASE-M04 for that manifest.
        SOASE-M01 (file not listed) sits on the unlisted mod file, so validate
        the mod file or its directory to see it. A single file is checked
        against the Layer index built earlier in this server, which a
        directory validation refreshes from disk.

        With ``output_path`` the full JSON report is written to that file,
        replacing any existing file, and the result is a summary (``report``,
        ``files_validated``, ``files_with_findings``, ``by_code``,
        ``top_files``, ``summary`` and ``codes``) instead of the per-file
        Diagnostics.

        Args:
            path: Path of a file or a directory.
            text: Current text of a file, for example an unsaved buffer; the
                file is read from disk when omitted. Not allowed for a
                directory.
            output_path: Report file; its directory must exist.
            min_severity: ``error``, ``warning`` or ``info``. Only findings at
                or above this severity are returned and counted.
        """
        minimum = _parse_min_severity(min_severity)
        location = Path(path)
        if location.is_dir():
            if text is not None:
                raise ValueError("text cannot be used with a directory")
            results = backend.validate_directory(location)
        else:
            results = {location: backend.validate_file(location, text)}
        shown = results if minimum is None else filter_min_severity(results, minimum)
        report = build_report(results, minimum)
        legend = legend_to_dict(
            backend.code_legend(item for found in shown.values() for item in found)
        )
        if output_path is not None:
            target = Path(output_path)
            write_report(target, format_json(report))
            result = summary_to_dict(report, target)
            result["summary"] = result.pop("counts")
            result["codes"] = legend
            return result
        return {
            "files": {str(file): _diagnostics_to_dicts(found) for file, found in shown.items()},
            "summary": dict(report.counts),
            "codes": legend,
        }

    @server.tool(annotations=_READ_ONLY)
    @_report_failures
    def diagnostic_codes(codes: list[str] | None = None) -> dict[str, Any]:
        """Explain Diagnostic codes: severity, title, explanation, cause and fix.

        Args:
            codes: Codes to look up, case-insensitive; every code when omitted.
                Codes that are not in the catalogue are listed in ``unknown``.
        """
        known, unknown = backend.diagnostic_codes(codes)
        return {"codes": [code_info_to_dict(info) for info in known], "unknown": unknown}

    @server.tool(annotations=_READ_ONLY)
    @_report_failures
    def describe(
        structure: str | None = None,
        field: str | None = None,
        game_version: str | None = None,
        path: str | None = None,
    ) -> dict[str, Any]:
        """Look up the Definitions: a field, a structure or the entity types.

        With ``structure`` and ``field`` the result holds ``found`` and the
        ``help`` of that field. With only ``structure`` it holds the structure
        ``definition``. With neither it holds the ``entityType`` values valid
        for the Game Version.

        Args:
            structure: Structure name, for example ``Ability``.
            field: Field key; requires ``structure``.
            game_version: Game Version name; the version of the Project that
                contains ``path`` when omitted.
            path: File or directory that selects the Project.
        """
        if field is not None and structure is None:
            raise ValueError("field requires structure")
        if structure is not None and field is None:
            found = backend.structure_definition(structure)
            if found is None:
                raise ValueError(f"unknown structure '{structure}'")
            return {"structure": structure, "definition": found}
        version = _version_for(backend, game_version, path)
        if structure is None:
            return {"game_version": version.value, "entity_types": backend.entity_types(version)}
        assert field is not None
        help_found = backend.field_help(structure, field, version)
        return {
            "found": help_found is not None,
            "help": None if help_found is None else field_help_to_dict(help_found),
        }

    @server.tool(annotations=_WRITES_IDEMPOTENT)
    @_report_failures
    def manifest_sync(path: str, write: bool = False, remove_stale: bool = False) -> dict[str, Any]:
        """Plan, and optionally write, the sync of a Project's manifests.

        The default is a dry run that returns a unified diff and changes
        nothing. With ``write`` set, each changed manifest is backed up to
        ``<name>.old`` and then replaced.

        Args:
            path: A file or directory of the Project.
            write: Write the changes instead of only reporting them.
            remove_stale: Also remove entries that match no file.
        """
        plan = backend.manifest_plan(Path(path), remove_stale=remove_stale)
        result = plan_to_dict(plan)
        result["dry_run"] = not write
        result["backups"] = []
        if write:
            records = backend.manifest_apply(plan)
            result["backups"] = [
                {"manifest": str(item.manifest_path), "backup": str(item.backup_path)}
                for item in records
            ]
        return result

    @server.tool(annotations=_WRITES_IDEMPOTENT)
    @_report_failures
    def research_standardize(path: str, write: bool = False) -> dict[str, Any]:
        """Plan, and optionally write, the standardization of research costs.

        Rewrites the Research Cost Block of the research subjects in the
        Project Layer to the effective ``research.tiers`` settings. The
        default is a dry run that returns the planned edits and changes
        nothing. With ``write`` set, each changed file is backed up to
        ``<name>.old`` and then replaced. Parent Layers and Reference Roots
        are never written. When the research settings are invalid, the call
        fails with the invalid settings and nothing is written.

        Args:
            path: A file or directory of the Project.
            write: Write the changes instead of only reporting them.
        """
        location = Path(path)
        config_problems = backend.research_settings_problems(location)
        if config_problems:
            details = "; ".join(f"{item.setting}: {item.message}" for item in config_problems)
            raise ValueError(f"invalid research settings, nothing was written: {details}")
        plan = backend.research_plan(location)
        result = research_plan_to_dict(plan)
        result["dry_run"] = not write
        result["backups"] = []
        if write:
            records = backend.research_apply(plan)
            result["backups"] = [
                {"file": str(item.manifest_path), "backup": str(item.backup_path)}
                for item in records
            ]
        return result

    @server.tool(annotations=_READ_ONLY)
    @_report_failures
    def get_config(path: str | None = None) -> dict[str, Any]:
        """Report the effective configuration of a Project.

        Each setting carries the source it came from. The Chain lists the
        Layers from lowest to highest with path, kind and whether the
        directory was found. The result also lists the Game Versions with
        their audit status and the gate tokens whose interpretation is
        unverified.

        Args:
            path: File or directory that selects the Project; the working
                directory when omitted.
        """
        return config_report(Path.cwd() if path is None else Path(path))

    @server.tool(annotations=_WRITES)
    @_report_failures
    def edit_layers(
        action: str,
        layers: list[str],
        index: int | None = None,
        path: str | None = None,
    ) -> dict[str, Any]:
        """Add, remove, move or reorder the parent Layers of a Project.

        Args:
            action: ``add`` inserts each entry at ``index`` or appends it,
                ``remove`` deletes entries, ``move`` places one configured
                entry at ``index``, ``reorder`` takes the complete new order.
            layers: Layer paths or ``@alias`` entries, lowest Layer first.
            index: Zero-based position, lowest Layer first.
            path: File or directory that selects the Project; the working
                directory when omitted.
        """
        location = Path.cwd() if path is None else Path(path)
        file, current = backend.edit_layers(location, action, layers, index)
        return {
            "file": str(file),
            "layers": current,
            "chain": [layer_to_dict(layer) for layer in backend.chain_layers(location)],
        }

    @server.tool(annotations=_WRITES_IDEMPOTENT)
    @_report_failures
    def configure(
        path: str | None = None,
        game_version: str | None = None,
        reference_root: str | None = None,
        layers: list[str] | None = None,
        mod_roots: list[str] | None = None,
        language: str | None = None,
        overwrite: bool = False,
        user: bool = False,
    ) -> dict[str, Any]:
        """Initialize the settings of a project, or set a user-level Reference Root.

        Creates ``soase.json`` in the project directory when none exists
        there. An existing file keeps its other keys; a key that already
        holds a different value is skipped unless ``overwrite`` is set.
        Invalid input is rejected and nothing is written. With ``user`` and a
        ``reference_root``, the root is written to the user-level file as the
        default for ``game_version`` (``defaultReferenceRoots``), replacing
        any value there, and the project file is written only when another
        value is supplied. Without ``user`` the user-level file is never
        changed. When no Reference Root is supplied, nothing is written for
        it; the result names the user-level default Reference Root in effect,
        if any. The result also carries the effective configuration and
        Chain, so missing Reference Roots and Layers show. A supplied
        Reference Root that is missing or holds no game data directory is
        still saved and yields an entry in ``warnings``.

        Args:
            path: Project directory; the working directory when omitted.
            game_version: Game Version name to store.
            reference_root: Directory of the base game data for
                ``game_version``, or for Rebellion 1.98 when that is omitted.
            layers: Parent Layer paths or ``@alias`` entries, lowest first.
            mod_roots: Mod Root directories, stored as ``modRoots``.
            language: Localization folder name, for example ``en``.
            overwrite: Replace values that differ from the supplied ones.
            user: Store ``reference_root`` in the user-level file. Has no
                effect without ``reference_root``.
        """
        version = None
        if game_version is not None:
            version = parse_game_version(game_version)
            if version is None:
                raise ValueError(f"unknown game version '{game_version}'")
        location = Path.cwd() if path is None else Path(path)
        result = backend.configure_project(
            location,
            game_version=version,
            reference_root=reference_root,
            layers=layers,
            mod_roots=mod_roots,
            language=language,
            overwrite=overwrite,
            user=user,
        )
        holder = result.user_file if result.user_file is not None else result.file
        problem = (
            None
            if reference_root is None or holder is None
            else backend.reference_root_problem(holder, reference_root)
        )
        default_root = result.default_reference_root
        return {
            "file": None if result.file is None else str(result.file),
            "user_file": None if result.user_file is None else str(result.user_file),
            "created": result.created,
            "warnings": [] if problem is None else [problem_to_dict(problem)],
            "set": list(result.set_keys),
            "skipped": list(result.skipped_keys),
            "unchanged": list(result.unchanged_keys),
            "default_reference_root": None if default_root is None else str(default_root),
            "config": config_report(location),
        }

    @server.resource(
        "soase://definitions/{structure}",
        name="definition",
        description="A structure Definition as JSON.",
        mime_type="application/json",
    )
    def definition(structure: str) -> str:
        """Return a structure Definition as JSON text.

        Args:
            structure: Structure name.
        """
        found = backend.structure_definition(structure)
        if found is None:
            raise ValueError(f"unknown structure '{structure}'")
        return json.dumps(found, indent=2)

    @server.resource(
        "soase://diagnostic-codes",
        name="diagnostic-codes",
        description="The severities and every Diagnostic code with its explanation, as JSON.",
        mime_type="application/json",
    )
    def diagnostic_code_catalogue() -> str:
        """Return the severities and the code catalogue as JSON text."""
        known, _ = backend.diagnostic_codes(None)
        return json.dumps(
            {
                "severities": {
                    severity.value: SEVERITY_DESCRIPTIONS[severity] for severity in Severity
                },
                "codes": [code_info_to_dict(info) for info in known],
            },
            indent=2,
        )

    return server


def main() -> None:
    """Run the MCP server over stdio.

    Logging goes to stderr because stdout carries the protocol.
    """
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    create_server().run("stdio")


if __name__ == "__main__":
    main()
