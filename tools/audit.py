"""Developer-only audit of the bundled Definitions against a Reference Root.

The script validates every supported file below a Reference Root with the
Engine, using that root as the only Layer, and reports where the Definitions
and the game data disagree. It is not a front end: it adds no CLI command,
MCP tool or console script, and the installed package does not contain it.

Usage::

    uv run python tools/audit.py --reference-root <path>
        [--game-version <version>] [--threshold N] [--output-dir <dir>]

Without ``--reference-root`` the root comes from the configuration that applies
to the current directory (``soase.json``, ``SOASE_REFERENCE_ROOT_<VERSION>`` or
the user-level file).

Outputs, written to the output directory (``audit-output/`` by default):

* ``audit-report.json``: every Diagnostic with its classification, the keys
  and enumeration values found in files but absent from the Definitions, and
  the Definition fields and enumeration members never found in any file.
* ``audit-summary.txt``: the human-readable summary, also printed.

Classification: a Diagnostic belongs to a signature (the unknown key, the
rejected enumeration value, or the code with its digits-normalised message).
A signature that occurs in at least ``--threshold`` distinct files is a
likely Definition gap; any other is a likely file problem.

Coverage: a field counts as seen when its key appears in a file of an
extension whose root structure reaches the field's structure. An
enumeration member counts as seen when it appears as a value anywhere.
Members and fields gated out for the Game Version are not listed.

Exit status: 0 when no Diagnostic is an error, 1 when the audit found errors,
2 when no usable Reference Root was supplied.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from soase_validator.engine.config import ENV_REFERENCE_ROOT_PREFIX
from soase_validator.engine.diagnostics import V01, V02, V05
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Range, Severity
from soase_validator.engine.parser import Node, parse, read_text_file
from soase_validator.engine.registry import (
    ConditionFieldDef,
    ConditionReferenceDef,
    IterativeFieldDef,
    Registry,
    StructureReferenceDef,
)
from soase_validator.engine.registry import Node as DefNode
from soase_validator.engine.structure import text_of
from soase_validator.engine.validator import ENTITY_EXTENSION, ENTITY_TYPE_ENUM
from soase_validator.engine.versions import (
    DEFAULT_REBELLION,
    GameVersion,
    gate_allows,
    parse_game_version,
)

DEFAULT_THRESHOLD = 3
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[1] / "audit-output"
REPORT_NAME = "audit-report.json"
SUMMARY_NAME = "audit-summary.txt"

GAP = "likely_definition_gap"
FILE_PROBLEM = "likely_file_problem"

_ENUM_MESSAGE = re.compile(r"^(?P<key>.+?): .* is not a valid value for ")
_DIGITS = re.compile(r"\d+")
_EXAMPLES = 5


def run_audit(
    reference_root: Path,
    version: GameVersion = DEFAULT_REBELLION,
    threshold: int = DEFAULT_THRESHOLD,
    *,
    engine: Engine | None = None,
) -> dict[str, Any]:
    """Validate every file of a Reference Root and build the report.

    The root is the only Layer: no parent Layer, other Reference Root or
    user-level default is read.

    Args:
        reference_root: The game data directory.
        version: The Game Version the Definitions are applied for.
        threshold: Number of distinct files from which a repeated key or
            value counts as a likely Definition gap.
        engine: Engine to use; a private Engine without user-level
            configuration and without a disk cache is built when omitted.

    Returns:
        The report as JSON-compatible data.

    Raises:
        ValueError: If ``threshold`` is below 1.
    """
    if threshold < 1:
        raise ValueError("threshold must be at least 1")
    root = Path(reference_root).resolve()
    with tempfile.TemporaryDirectory() as scratch:
        active = engine or Engine(
            user_config_path=Path(scratch) / "config.json",
            env={},
            layer_cache=LayerCache(use_disk=False),
        )
        active.set_editor_settings(
            {"gameVersion": version.value, "modRoots": [str(root)], "layers": []}
        )
        results = active.validate_directory(root)
        registry = active.registry
    files = sorted(results)
    entries = _collect(results, root)
    signature_files: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for entry in entries:
        signature_files[entry["signature"]].add(entry["file"])
    diagnostics = []
    for entry in entries:
        count = len(signature_files[entry["signature"]])
        diagnostics.append(
            {
                "file": entry["file"],
                "line": entry["line"],
                "column": entry["column"],
                "severity": entry["severity"],
                "code": entry["code"],
                "message": entry["message"],
                "signature": list(entry["signature"]),
                "distinct_files": count,
                "classification": GAP if count >= threshold else FILE_PROBLEM,
            }
        )
    seen_keys, seen_values = _seen(files, registry, version)
    return {
        "game_version": version.value,
        "threshold": threshold,
        "files_validated": len(files),
        "totals": _totals(diagnostics),
        "diagnostics": diagnostics,
        "unknown_keys": _unknown(entries, "key"),
        "unknown_enum_values": _unknown(entries, "value"),
        "unused_fields": _unused_fields(registry, version, seen_keys),
        "unused_enum_values": _unused_enum_values(registry, version, seen_values),
    }


def _collect(results: dict[Path, list[Diagnostic]], root: Path) -> list[dict[str, Any]]:
    """Flatten Diagnostics into entries with their signatures.

    Args:
        results: Diagnostics per file.
        root: The Reference Root, for relative file names.

    Returns:
        One entry per Diagnostic in file and position order.
    """
    entries: list[dict[str, Any]] = []
    for path in sorted(results):
        lines: list[str] | None = None
        for diagnostic in sorted(results[path], key=lambda d: (d.range.start, d.code)):
            if lines is None and _needs_text(diagnostic):
                lines = _read_lines(path)
            signature = _signature(diagnostic, lines or [])
            entries.append(
                {
                    "file": _relative(path, root),
                    "line": diagnostic.range.start.line + 1,
                    "column": diagnostic.range.start.col + 1,
                    "severity": diagnostic.severity.value,
                    "code": diagnostic.code,
                    "message": diagnostic.message,
                    "signature": signature,
                }
            )
    return entries


def _needs_text(diagnostic: Diagnostic) -> bool:
    """Tell whether the signature of a Diagnostic reads the offending text.

    Args:
        diagnostic: The Diagnostic.

    Returns:
        True for an unknown key, an unknown entity type or a rejected
        enumeration value.
    """
    return diagnostic.code in (V01.code, V02.code) or _enum_key(diagnostic) is not None


def _enum_key(diagnostic: Diagnostic) -> str | None:
    """Extract the key of a rejected enumeration value from its message.

    Args:
        diagnostic: The Diagnostic.

    Returns:
        The key, or None when the Diagnostic is not an enumeration failure.
    """
    if diagnostic.code != V05.code:
        return None
    found = _ENUM_MESSAGE.match(diagnostic.message)
    return found.group("key") if found else None


def _read_lines(path: Path) -> list[str]:
    """Read the lines of a file the way the parser numbers them.

    Args:
        path: The file.

    Returns:
        The lines, or an empty list when the file cannot be read.
    """
    try:
        return read_text_file(path).split("\n")
    except OSError:
        return []


def _slice(lines: Sequence[str], where: Range) -> str:
    """Return the text of a single-line range, without surrounding quotes.

    Args:
        lines: The file lines.
        where: The range.

    Returns:
        The text, or an empty string for a range outside the lines or over
        several lines.
    """
    start, end = where.start, where.end
    if start.line != end.line or start.line >= len(lines):
        return ""
    text = lines[start.line][start.col : end.col].rstrip("\r")
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1]
    return text


def _signature(diagnostic: Diagnostic, lines: Sequence[str]) -> tuple[str, ...]:
    """Build the signature that groups equivalent Diagnostics across files.

    Args:
        diagnostic: The Diagnostic.
        lines: Lines of its file, used for key and value text.

    Returns:
        ``("key", key)`` for an unknown key, ``("value", key, value)`` for a
        rejected enumeration value or entity type, otherwise ``("message",
        code, message)`` with digit runs replaced by ``#``.
    """
    if diagnostic.code == V02.code:
        key = _slice(lines, diagnostic.range)
        if key:
            return ("key", key)
    elif diagnostic.code == V01.code:
        value = _slice(lines, diagnostic.range)
        if value:
            return ("value", "entityType", value)
    else:
        key = _enum_key(diagnostic)
        if key is not None:
            value = _slice(lines, diagnostic.range)
            return ("value", key, value)
    return ("message", diagnostic.code, _DIGITS.sub("#", diagnostic.message))


def _relative(path: Path, root: Path) -> str:
    """Name a file relative to the Reference Root with forward slashes.

    Args:
        path: The file.
        root: The Reference Root.

    Returns:
        The relative path, or the path itself when it lies elsewhere.
    """
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _totals(diagnostics: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Count Diagnostics by severity, classification and code.

    Args:
        diagnostics: Report entries.

    Returns:
        The counts.
    """
    severity: dict[str, int] = defaultdict(int)
    classification: dict[str, int] = defaultdict(int)
    code: dict[str, int] = defaultdict(int)
    total = 0
    for entry in diagnostics:
        total += 1
        severity[entry["severity"]] += 1
        classification[entry["classification"]] += 1
        code[entry["code"]] += 1
    return {
        "diagnostics": total,
        "errors": severity.get(Severity.ERROR.value, 0),
        "by_severity": dict(sorted(severity.items())),
        "by_classification": dict(sorted(classification.items())),
        "by_code": dict(sorted(code.items())),
    }


def _unknown(entries: Iterable[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """List keys or enumeration values that files use and Definitions lack.

    Args:
        entries: Collected Diagnostic entries.
        kind: ``"key"`` or ``"value"``.

    Returns:
        One item per distinct key (or key and value) with its file count and
        a few example files, most widespread first.
    """
    found: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for entry in entries:
        signature = entry["signature"]
        if signature[0] == kind:
            found[signature[1:]].add(entry["file"])
    items = []
    for names, files in found.items():
        item: dict[str, Any] = {"key": names[0]}
        if kind == "value":
            item["value"] = names[1]
        item["file_count"] = len(files)
        item["examples"] = sorted(files)[:_EXAMPLES]
        items.append(item)
    return sorted(items, key=lambda i: (-i["file_count"], i["key"], i.get("value", "")))


def _seen(
    files: Iterable[Path], registry: Registry, version: GameVersion
) -> tuple[dict[str, set[str]], set[str]]:
    """Collect the keys per file extension and all values found in files.

    Args:
        files: Files that were validated.
        registry: The Definitions.
        version: Game Version used for parsing.

    Returns:
        The keys seen per lowercase extension and the set of value texts.
    """
    keys: dict[str, set[str]] = defaultdict(set)
    values: set[str] = set()
    for path in files:
        suffix = path.suffix.casefold()
        if suffix != ENTITY_EXTENSION and registry.structure_for_extension(suffix) is None:
            continue
        try:
            parsed = parse(read_text_file(path), path, version)
        except OSError:
            continue
        for node in _walk_nodes(parsed.nodes):
            keys[suffix].add(node.key)
            text = text_of(node.value)
            if text is not None:
                values.add(text)
    return keys, values


def _walk_nodes(nodes: Iterable[Node]) -> Iterator[Node]:
    """Yield every file node, depth first.

    Args:
        nodes: Sibling nodes.

    Yields:
        Each node and its descendants.
    """
    for node in nodes:
        yield node
        yield from _walk_nodes(node.children)


def _root_structures(registry: Registry) -> dict[str, list[str]]:
    """Map each file extension to the names of its root structures.

    Args:
        registry: The Definitions.

    Returns:
        Lowercase extension to structure names. The ``.entity`` roots are
        the structures named by the ``entityType`` enumeration members.
    """
    roots: dict[str, list[str]] = defaultdict(list)
    for name in registry.structure_names:
        extension = getattr(registry.structure(name), "extension", None)
        if extension:
            roots[extension.casefold()].append(name)
    entity = registry.enum(ENTITY_TYPE_ENUM)
    if entity is not None:
        for member in entity.values:
            if registry.structure(member.name) is not None:
                roots[ENTITY_EXTENSION].append(member.name)
    return roots


def _reachable(registry: Registry, start: str) -> set[str]:
    """Find every structure a root structure reaches through references.

    Args:
        registry: The Definitions.
        start: Root structure name.

    Returns:
        The names of the structures reached, including ``start``.
    """
    reached: set[str] = set()
    pending = [start]
    while pending:
        name = pending.pop()
        structure = registry.structure(name)
        if name in reached or structure is None:
            continue
        reached.add(name)
        for node in _all_nodes(structure.children):
            if isinstance(node, StructureReferenceDef):
                pending.append(node.structure)
            elif isinstance(node, ConditionReferenceDef):
                pending.extend(node.cases.values())
    return reached


def _all_nodes(nodes: Iterable[DefNode]) -> Iterator[DefNode]:
    """Yield Definition nodes including those nested in blocks and branches.

    Structure references are not followed.

    Args:
        nodes: Sibling Definition nodes.

    Yields:
        Each node and its nested nodes.
    """
    for node in nodes:
        yield node
        if isinstance(node, IterativeFieldDef):
            yield from _all_nodes(node.children)
        elif isinstance(node, ConditionFieldDef):
            for branch in (node.branches or {}).values():
                yield from _all_nodes(branch)


def _node_keys(node: DefNode) -> tuple[str, ...]:
    """List the file keys a Definition node stands for.

    Args:
        node: The Definition node.

    Returns:
        The key, and the count key for an iterative field.
    """
    if isinstance(node, IterativeFieldDef):
        return (node.name, node.count_key)
    return (node.name,)


def _unused_fields(
    registry: Registry, version: GameVersion, seen: dict[str, set[str]]
) -> list[dict[str, Any]]:
    """List Definition fields whose key no relevant file uses.

    Args:
        registry: The Definitions.
        version: Game Version; gated-out structures and fields are skipped.
        seen: Keys seen per extension.

    Returns:
        One item per structure and key, sorted. Structures that no root
        structure reaches are not listed.
    """
    reaching: dict[str, set[str]] = defaultdict(set)
    for extension, roots in _root_structures(registry).items():
        for root in roots:
            for name in _reachable(registry, root):
                reaching[name].add(extension)
    items: list[dict[str, Any]] = []
    for name in sorted(reaching):
        structure = registry.structure(name)
        if structure is None or not gate_allows(structure.version, version):
            continue
        used: set[str] = set()
        for extension in reaching[name]:
            used |= seen.get(extension, set())
        reported: set[str] = set()
        for node in _all_nodes(structure.children):
            if not gate_allows(getattr(node, "version", None), version):
                continue
            for key in _node_keys(node):
                if key not in used and key not in reported:
                    reported.add(key)
                    items.append({"structure": name, "field": key})
    return items


def _unused_enum_values(
    registry: Registry, version: GameVersion, seen_values: set[str]
) -> list[dict[str, Any]]:
    """List enumeration members that no file uses as a value.

    Args:
        registry: The Definitions.
        version: Game Version; gated-out enumerations and members are skipped.
        seen_values: Every value text found in files.

    Returns:
        One item per enumeration and member, in enumeration name order.
    """
    items: list[dict[str, Any]] = []
    for name in registry.enum_names:
        enum = registry.enum(name)
        if enum is None or not gate_allows(enum.version, version):
            continue
        for member in enum.values:
            if gate_allows(member.version, version) and member.name not in seen_values:
                items.append({"enum": name, "value": member.name})
    return items


def format_summary(report: dict[str, Any]) -> str:
    """Render the human-readable summary of a report.

    Args:
        report: A report from :func:`run_audit`.

    Returns:
        The summary text.
    """
    totals = report["totals"]
    lines = [
        f"Audit for {report['game_version']}",
        f"Files validated: {report['files_validated']}",
        f"Diagnostics: {totals['diagnostics']} ({totals['errors']} errors)",
        f"Gap threshold: {report['threshold']} distinct files",
        "",
        "By classification:",
    ]
    lines += [f"  {name}: {count}" for name, count in totals["by_classification"].items()]
    lines += ["", "By code:"]
    lines += [f"  {name}: {count}" for name, count in totals["by_code"].items()]
    lines += ["", f"Keys in files but not in the Definitions: {len(report['unknown_keys'])}"]
    lines += [f"  {i['key']} ({i['file_count']} files)" for i in report["unknown_keys"][:20]]
    values = report["unknown_enum_values"]
    lines += ["", f"Enumeration values rejected by the Definitions: {len(values)}"]
    lines += [f"  {i['key']} = {i['value']!r} ({i['file_count']} files)" for i in values[:20]]
    lines += ["", f"Definition fields never seen: {len(report['unused_fields'])}"]
    lines += [f"  {i['structure']}.{i['field']}" for i in report["unused_fields"][:20]]
    lines += ["", f"Enumeration members never seen: {len(report['unused_enum_values'])}"]
    lines += [f"  {i['enum']}: {i['value']!r}" for i in report["unused_enum_values"][:20]]
    lines += ["", f"Full detail: {REPORT_NAME}", ""]
    return "\n".join(lines)


def write_report(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    """Write the JSON report and the summary.

    Args:
        report: A report from :func:`run_audit`.
        output_dir: Directory for the files; created when missing.

    Returns:
        The paths of the JSON report and of the summary.

    Raises:
        OSError: If a file cannot be written.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / REPORT_NAME
    summary_path = output_dir / SUMMARY_NAME
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", "utf-8")
    summary_path.write_text(format_summary(report), "utf-8")
    return report_path, summary_path


def find_reference_root(explicit: str | None, version: GameVersion) -> Path | None:
    """Pick the Reference Root from the option or the configuration.

    Args:
        explicit: The ``--reference-root`` value, or None.
        version: The Game Version the root belongs to.

    Returns:
        The root, or None when neither the option nor the configuration of
        the current directory (including ``SOASE_REFERENCE_ROOT_<VERSION>``)
        supplies one.
    """
    if explicit:
        return Path(explicit).expanduser()
    return Engine().resolve_settings(Path.cwd()).reference_roots.get(version)


def _parser() -> argparse.ArgumentParser:
    """Build the command-line parser.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(
        prog="audit.py",
        description="Audit the bundled Definitions against a Reference Root.",
    )
    parser.add_argument(
        "--reference-root",
        metavar="PATH",
        help=(
            "Game data directory to audit; defaults to the configured Reference Root "
            f"or {ENV_REFERENCE_ROOT_PREFIX}<VERSION>."
        ),
    )
    parser.add_argument(
        "--game-version",
        default=DEFAULT_REBELLION.value,
        metavar="VERSION",
        help=f"Game Version of the root (default {DEFAULT_REBELLION.value}).",
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_THRESHOLD,
        metavar="N",
        help=(
            "Distinct files that make a repeated finding a Definition gap "
            f"(default {DEFAULT_THRESHOLD})."
        ),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        metavar="DIR",
        help="Directory for the report files (default: audit-output in the repository).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the audit from the command line.

    Args:
        argv: Arguments without the program name; ``sys.argv`` when omitted.

    Returns:
        0 when the audit found no errors, 1 when it found errors, 2 when the
        arguments or the Reference Root are unusable.
    """
    args = _parser().parse_args(argv)
    version = parse_game_version(args.game_version)
    if version is None:
        print(f"error: unknown Game Version '{args.game_version}'", file=sys.stderr)
        return 2
    if args.threshold < 1:
        print("error: --threshold must be at least 1", file=sys.stderr)
        return 2
    root = find_reference_root(args.reference_root, version)
    if root is None:
        print(
            "error: no Reference Root supplied. Pass --reference-root PATH, configure one "
            f"for {version.value}, or set {ENV_REFERENCE_ROOT_PREFIX}{version.name}.",
            file=sys.stderr,
        )
        return 2
    if not root.is_dir():
        print(f"error: Reference Root is not a directory: {root}", file=sys.stderr)
        return 2
    report = run_audit(root, version, args.threshold)
    report_path, _ = write_report(report, args.output_dir)
    print(format_summary(report))
    print(f"Report written to {report_path}")
    return 1 if report["totals"]["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
