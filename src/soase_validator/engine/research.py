"""Plan and apply research cost standardization.

``research_plan`` is a pure read of the Project Layer: it finds research
subject entity files and lists the Research Cost Block value lines that
differ from the effective tier costs. ``research_apply`` writes those lines
with ``<name>.old`` backups and atomic replacement, through the helpers of
``manifest_apply``. Parent Layers and Reference Roots are never read for
subjects and never written.
"""

from __future__ import annotations

import math
import os
import re
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from soase_validator.engine.chain import Chain
from soase_validator.engine.config import ResearchPrefs, ResearchTierCost
from soase_validator.engine.manifest_apply import BACKUP_SUFFIX, _decode, _encode_like, _replace
from soase_validator.engine.manifests import BackupRecord

ENTITY_SUFFIX = ".entity"
RESEARCH_SUBJECT = "ResearchSubject"

_TOP_KEY = re.compile(r"^(\S+)(?:[ \t]+(.*))?$")
_SUB_KEY = re.compile(r"^([ \t]+)(\S+)[ \t]+(\S+)")
_VALUE_START = re.compile(r"[ \t]*\S+[ \t]+")
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_INTEGER = re.compile(r"[-+]?\d+")
_COST_BLOCKS = ("BaseCost", "PerLevelCostIncrease")
_RESOURCES = ("credits", "metal", "crystal")


@dataclass(frozen=True, slots=True)
class ResearchEdit:
    """One value line of a Research Cost Block that changes.

    Attributes:
        file: The research subject file, inside the Project Layer.
        line: Zero-based line number.
        key: The key path of the value, such as ``BaseCost.metal``.
        old: The current line without its line ending.
        new: The replacement line without its line ending.
    """

    file: Path
    line: int
    key: str
    old: str
    new: str


@dataclass(frozen=True, slots=True)
class CostDifference:
    """One Research Cost Block value that differs from its setting.

    Attributes:
        key: The key path, such as ``BaseCost.metal``.
        line: Zero-based line of the value.
        current: The value text in the file.
        wanted: The configured value.
        old_line: The current line without its line ending.
        new_line: The line with the configured value.
    """

    key: str
    line: int
    current: str
    wanted: float
    old_line: str
    new_line: str


@dataclass(frozen=True, slots=True)
class ResearchComparison:
    """The outcome of comparing one entity file with the research settings.

    Attributes:
        is_subject: Whether the root structure is ``ResearchSubject``.
        tier: The integer Tier, or None.
        tier_line: Zero-based line of the ``Tier`` key.
        tier_end: Zero-based exclusive end column of the ``Tier`` value.
        differences: The differing values, ordered by line.
        problem: Why the subject cannot be compared, or None.
        unconfigured: Whether the problem is a tier with no configured value.
    """

    is_subject: bool
    tier: int | None = None
    tier_line: int = 0
    tier_end: int = 0
    differences: tuple[CostDifference, ...] = ()
    problem: str | None = None
    unconfigured: bool = False


@dataclass(frozen=True, slots=True)
class ResearchPlan:
    """The outcome of planning a research standardization.

    Attributes:
        edits: Line replacements, ordered by file and line.
        problems: One message per file or setting that could not be
            planned. Such files get no edits.
    """

    edits: tuple[ResearchEdit, ...] = ()
    problems: tuple[str, ...] = ()


def research_plan(project: Path, prefs: ResearchPrefs, chain: Chain | None) -> ResearchPlan:
    """Plan the rewrite of research subject cost blocks.

    Args:
        project: The Project directory, used as the only Layer when no Chain
            is given.
        prefs: The effective research tier costs.
        chain: The Chain of the Project, or None. Only its Project Layers
            are read.

    Returns:
        The plan. Nothing is written.
    """
    edits: list[ResearchEdit] = []
    problems: list[str] = []
    for file in _subject_candidates(project, chain):
        try:
            data = file.read_bytes()
        except OSError as error:
            problems.append(f"{file}: cannot read file: {error}")
            continue
        found, file_edits, problem = _plan_file(file, _decode(data), prefs)
        if problem is not None:
            problems.append(problem)
        elif found:
            edits.extend(file_edits)
    return ResearchPlan(tuple(edits), tuple(problems))


def research_apply(plan: ResearchPlan) -> list[BackupRecord]:
    """Write the edits of a plan.

    Every file is read, checked and encoded before any file is touched. Each
    file is then backed up to ``<name>.old`` and replaced.

    Args:
        plan: The plan. Problems are not applied.

    Returns:
        One record per written file, in plan order.

    Raises:
        ValueError: If a file changed on disk since it was planned.
        UnicodeEncodeError: If the new text cannot be encoded the way the
            file is stored.
        OSError: If a backup or write fails. The failing file keeps its
            original content and no temporary file remains.
    """
    by_file: dict[Path, list[ResearchEdit]] = {}
    for edit in plan.edits:
        by_file.setdefault(edit.file, []).append(edit)

    prepared: list[tuple[Path, bytes]] = []
    for file, edits in by_file.items():
        current = file.read_bytes()
        lines = _decode(current).split("\n")
        for edit in edits:
            if edit.line >= len(lines) or lines[edit.line].rstrip("\r") != edit.old:
                raise ValueError(f"{file.name} changed since it was planned")
            ending = "\r" if lines[edit.line].endswith("\r") else ""
            lines[edit.line] = edit.new + ending
        prepared.append((file, _encode_like(current, "\n".join(lines))))

    records: list[BackupRecord] = []
    for file, data in prepared:
        backup = file.with_name(file.name + BACKUP_SUFFIX)
        shutil.copy2(file, backup)
        _replace(file, data)
        records.append(BackupRecord(file, backup))
    return records


def format_cost(value: float) -> str:
    """Format a setting the way research subject files write numbers.

    Args:
        value: A finite, non-negative setting.

    Returns:
        The value with six fraction digits, for example ``600.000000``.
    """
    return f"{value:.6f}"


def format_research_plan(plan: ResearchPlan) -> str:
    """Render the edits of a plan, grouped by file.

    Args:
        plan: The plan.

    Returns:
        One line per file followed by one indented ``key: old -> new`` line
        per edit, each ending in a newline; empty when there are no edits.
    """
    lines: list[str] = []
    current: Path | None = None
    for edit in plan.edits:
        if edit.file != current:
            current = edit.file
            lines.append(str(edit.file))
        lines.append(f"  {edit.key}: {_value_of(edit.old)} -> {_value_of(edit.new)}")
    return "".join(f"{line}\n" for line in lines)


def _value_of(line: str) -> str:
    """Extract the value token of a key and value line.

    Args:
        line: An indented or top-level key and value line.

    Returns:
        The second token, or the stripped line when it has none.
    """
    parts = line.split()
    return parts[1] if len(parts) > 1 else line.strip()


def _subject_candidates(project: Path, chain: Chain | None) -> Iterator[Path]:
    """Yield the entity files of the Project Layers.

    Args:
        project: The Project directory used when there is no Chain.
        chain: The Chain, or None.

    Yields:
        Each ``.entity`` file once, in sorted order per Layer.
    """
    if chain is None:
        roots = [project if project.is_dir() else project.parent]
    else:
        roots = [layer.path for layer in chain.layers if layer.kind == "project"]
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        found: list[Path] = []
        for directory, _, names in os.walk(root):
            found.extend(
                Path(directory, name) for name in names if name.lower().endswith(ENTITY_SUFFIX)
            )
        for file in sorted(found):
            key = file.resolve()
            if key not in seen:
                seen.add(key)
                yield file


def compare_research_subject(text: str, prefs: ResearchPrefs) -> ResearchComparison:
    """Compare the Research Cost Block of one entity file with the settings.

    This is the single comparison behind ``research_plan`` and the research
    cost mismatch Diagnostic.

    Args:
        text: The decoded text of an entity file.
        prefs: The effective research tier costs.

    Returns:
        The comparison. ``is_subject`` is False for a file that is not a
        research subject. ``problem`` is set, and ``differences`` is empty,
        when the subject cannot be compared.
    """
    lines = text.split("\n")
    top = _top_level(lines)
    entity_type = top.get("entityType")
    if entity_type is None or entity_type[1].strip().strip('"') != RESEARCH_SUBJECT:
        return ResearchComparison(False)

    tier_entry = top.get("Tier")
    if tier_entry is None or _INTEGER.fullmatch(tier_entry[1].strip()) is None:
        return ResearchComparison(True, problem="research subject has no integer Tier")
    tier = int(tier_entry[1].strip())
    tier_line = tier_entry[0]
    tier_end = len(lines[tier_line].rstrip("\r").rstrip())
    cost = prefs.tiers.get(tier)
    if cost is None:
        return ResearchComparison(
            True,
            tier,
            tier_line,
            tier_end,
            problem=f"no research cost is configured for tier {tier}",
            unconfigured=True,
        )

    differences: list[CostDifference] = []
    for key, wanted in _targets(cost):
        located = _locate(lines, top, key)
        if located is None:
            return ResearchComparison(
                True, tier, tier_line, tier_end, problem=f"research subject has no {key} value line"
            )
        index, old_value = located
        if _NUMBER.fullmatch(old_value) is None:
            return ResearchComparison(
                True, tier, tier_line, tier_end, problem=f"{key} is not a number"
            )
        if _same_number(old_value, wanted):
            continue
        line = lines[index].rstrip("\r")
        differences.append(
            CostDifference(
                key, index, old_value, wanted, line, _replace_value(line, old_value, wanted)
            )
        )
    differences.sort(key=lambda difference: difference.line)
    return ResearchComparison(True, tier, tier_line, tier_end, tuple(differences))


def _plan_file(
    file: Path, text: str, prefs: ResearchPrefs
) -> tuple[bool, list[ResearchEdit], str | None]:
    """Plan the edits of one entity file.

    Args:
        file: The file, for messages and edits.
        text: Its decoded text.
        prefs: The effective research tier costs.

    Returns:
        Whether the file is a research subject, its edits, and a problem
        message when it is a subject that cannot be planned.
    """
    comparison = compare_research_subject(text, prefs)
    if not comparison.is_subject:
        return False, [], None
    if comparison.problem is not None:
        return True, [], f"{file}: {comparison.problem}"
    edits = [
        ResearchEdit(file, d.line, d.key, d.old_line, d.new_line) for d in comparison.differences
    ]
    return True, edits, None


def _top_level(lines: list[str]) -> dict[str, tuple[int, str]]:
    """Index the top-level keys of an entity file.

    Args:
        lines: The file lines.

    Returns:
        For each key at column zero, the zero-based line and the value text
        of its first occurrence.
    """
    found: dict[str, tuple[int, str]] = {}
    for index, raw in enumerate(lines):
        line = raw.rstrip("\r")
        if not line or line[0] in " \t" or line.startswith("//"):
            continue
        match = _TOP_KEY.match(line)
        if match is not None and match.group(1) not in found:
            found[match.group(1)] = (index, match.group(2) or "")
    return found


def _targets(cost: ResearchTierCost) -> list[tuple[str, float]]:
    """List the ten Research Cost Block values of a tier.

    Args:
        cost: The effective tier cost.

    Returns:
        Pairs of key path and value.
    """
    targets = [
        ("BaseUpgradeTime", cost.base_upgrade_time),
        ("PerLevelUpgradeTime", cost.per_level_upgrade_time),
    ]
    for block, values in (
        ("BaseCost", cost.base_cost),
        ("PerLevelCostIncrease", cost.per_level_cost_increase),
    ):
        targets.extend((f"{block}.{name}", getattr(values, name)) for name in _RESOURCES)
    return targets


def _locate(lines: list[str], top: dict[str, tuple[int, str]], key: str) -> tuple[int, str] | None:
    """Find the line and value text of one cost key.

    Args:
        lines: The file lines.
        top: The top-level key index.
        key: ``Name`` for a top-level number or ``Block.resource`` for a
            sub-key of a cost block.

    Returns:
        The zero-based line and the current value token, or None when the
        key is absent.
    """
    block, _, resource = key.partition(".")
    if not resource:
        entry = top.get(block)
        if entry is None or not entry[1].strip():
            return None
        return entry[0], entry[1].split()[0]
    entry = top.get(block)
    if entry is None or block not in _COST_BLOCKS:
        return None
    for index in range(entry[0] + 1, len(lines)):
        line = lines[index].rstrip("\r")
        if line and line[0] not in " \t":
            break
        match = _SUB_KEY.match(line)
        if match is not None and match.group(2) == resource:
            return index, match.group(3)
    return None


def _same_number(current: str, wanted: float) -> bool:
    """Tell whether a file value already equals a setting.

    Args:
        current: The number text in the file.
        wanted: The setting.

    Returns:
        True when the value equals the setting as it would be written.
    """
    value = float(current)
    return math.isfinite(value) and value == float(format_cost(wanted))


def _replace_value(line: str, old_value: str, wanted: float) -> str:
    """Swap the value token of a line and keep the rest.

    Args:
        line: The line without its line ending.
        old_value: The value token to replace.
        wanted: The setting to write.

    Returns:
        The new line.
    """
    prefix = _VALUE_START.match(line)
    start = prefix.end() if prefix is not None else line.index(old_value)
    return line[:start] + format_cost(wanted) + line[start + len(old_value) :]


__all__ = [
    "ENTITY_SUFFIX",
    "RESEARCH_SUBJECT",
    "ResearchEdit",
    "ResearchPlan",
    "format_cost",
    "format_research_plan",
    "research_apply",
    "research_plan",
]
