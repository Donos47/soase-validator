"""Golden-file test: audit the base game files against a committed baseline.

The base game data contains known defects that the Definitions keep
reporting, so the error and warning findings are compared with
``golden_baseline.json`` instead of being required to be empty.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from soase_validator.engine.diagnostics import D01, P04, R01, V01, V02, V04, V05, X01
from soase_validator.engine.model import Severity
from soase_validator.engine.versions import GameVersion

_TOOL = Path(__file__).resolve().parents[1] / "tools" / "audit.py"
_BASELINE = Path(__file__).with_name("golden_baseline.json")
_spec = importlib.util.spec_from_file_location("audit_tool_golden", _TOOL)
assert _spec is not None and _spec.loader is not None
audit = importlib.util.module_from_spec(_spec)
sys.modules["audit_tool_golden"] = audit
_spec.loader.exec_module(audit)

AUDITED_VERSION = GameVersion.REBELLION_198
ALWAYS_FATAL = (X01.code, D01.code, V02.code)
ALLOWED_ENTITY_TYPES = frozenset({"Weapon"})
COUNTED_SEVERITIES = (Severity.ERROR.value, Severity.WARNING.value)
_REFERENCE_KIND = re.compile(r"^Unresolved (?P<kind>\S+) reference ")

Key = tuple[str, str, str, str]


def _shape(entry: dict[str, Any]) -> str:
    """Reduce a report entry to a shape that contains no game content.

    Args:
        entry: A diagnostic entry of an audit report.

    Returns:
        The reference kind for an unresolved reference, the key for a
        rejected enumeration value, the entity type for a rejected entity
        type, a fixed label for a skipped line or a missing required key, otherwise the signature
        with digit runs replaced by ``#``.
    """
    code, signature = entry["code"], entry["signature"]
    if code == R01.code:
        found = _REFERENCE_KIND.match(entry["message"])
        return found.group("kind") if found else "unknown"
    if code == V05.code and signature[0] == "value":
        return str(signature[1])
    if code == V01.code and signature[0] == "value":
        return str(signature[2])
    if code == P04.code:
        return "skipped line"
    if code == V04.code:
        return "required key missing"
    return "/".join(signature[:2])


def finding_counts(report: dict[str, Any]) -> Counter[Key]:
    """Count the error and warning findings of a report.

    Args:
        report: A report from the audit routine.

    Returns:
        Counts keyed by (code, severity, lowercase file extension, shape).
    """
    counts: Counter[Key] = Counter()
    for entry in report["diagnostics"]:
        if entry["severity"] not in COUNTED_SEVERITIES:
            continue
        kind = Path(entry["file"]).suffix.casefold()
        counts[(entry["code"], entry["severity"], kind, _shape(entry))] += 1
    return counts


def load_baseline(path: Path = _BASELINE) -> Counter[Key]:
    """Read the committed baseline.

    Args:
        path: The baseline JSON file.

    Returns:
        Counts keyed by (code, severity, file kind, shape).
    """
    rows = json.loads(path.read_text(encoding="utf-8"))["findings"]
    return Counter(
        {(r["code"], r["severity"], r["file_kind"], r["shape"]): r["count"] for r in rows}
    )


def compare(found: Counter[Key], baseline: Counter[Key]) -> list[str]:
    """Describe every difference between found findings and the baseline.

    Args:
        found: Finding counts of the audit.
        baseline: The committed counts.

    Returns:
        One message per fatal finding or count difference; empty when equal.
    """
    problems: list[str] = []
    for (code, severity, kind, shape), count in sorted(found.items()):
        label = f"{code} {severity} {kind} {shape!r}"
        unlisted_type = code == V01.code and shape not in ALLOWED_ENTITY_TYPES
        if code in ALWAYS_FATAL or unlisted_type:
            problems.append(f"fatal finding {label}: {count}")
    for key in sorted(set(found) | set(baseline)):
        have, want = found.get(key, 0), baseline.get(key, 0)
        if have == want:
            continue
        label = f"{key[0]} {key[1]} {key[2]} {key[3]!r}"
        if want == 0:
            problems.append(f"new finding {label}: {have}")
        elif have > want:
            problems.append(f"more findings than baseline {label}: {have} > {want}")
        else:
            problems.append(
                f"fewer findings than baseline {label}: {have} < {want}; update baseline"
            )
    return problems


@pytest.mark.parametrize("version", list(GameVersion), ids=lambda v: v.value)
def test_reference_root_matches_baseline(version: GameVersion) -> None:
    root = audit.find_reference_root(None, version)
    if root is None or not root.is_dir():
        pytest.skip(
            f"no Reference Root for {version.value}: configure one or set "
            f"SOASE_REFERENCE_ROOT_{version.name} to a directory with the game files"
        )
    if version is not AUDITED_VERSION:
        pytest.skip(f"{version.value} is unaudited and has no golden baseline")

    report = audit.run_audit(root, version)

    problems = compare(finding_counts(report), load_baseline())
    assert not problems, "golden baseline mismatch:\n" + "\n".join(problems)


def _row(code: str, severity: Severity, kind: str, shape: str) -> Key:
    return (code, severity.value, kind, shape)


def test_finding_counts_include_errors_and_warnings_only() -> None:
    def entry(code: str, severity: Severity) -> dict[str, Any]:
        return {
            "code": code,
            "severity": severity.value,
            "file": "a.entity",
            "message": "Unresolved Brush reference 'x'",
            "signature": ["key", "k"],
        }

    report = {
        "diagnostics": [
            entry(R01.code, Severity.WARNING),
            entry(V05.code, Severity.ERROR),
            entry(V05.code, Severity.INFO),
        ]
    }

    assert finding_counts(report) == Counter(
        {
            _row(R01.code, Severity.WARNING, ".entity", "Brush"): 1,
            _row(V05.code, Severity.ERROR, ".entity", "key/k"): 1,
        }
    )


def test_compare_accepts_equal_counts() -> None:
    baseline = Counter({_row(R01.code, R01.severity, ".entity", "Brush"): 2})

    assert compare(Counter(baseline), baseline) == []


def test_compare_flags_new_higher_and_lower_counts() -> None:
    brush = _row(R01.code, R01.severity, ".entity", "Brush")
    baseline = Counter({brush: 2})

    assert any(
        "new finding" in p
        for p in compare(Counter({_row(P04.code, P04.severity, ".str", "x"): 1}), baseline)
    )
    assert any("more findings" in p for p in compare(Counter({brush: 3}), baseline))
    assert any("fewer findings" in p for p in compare(Counter({brush: 1}), baseline))


def test_compare_treats_listed_fatal_codes_as_fatal() -> None:
    fatal = Counter({_row(V02.code, V02.severity, ".entity", "key/Foo"): 1})

    problems = compare(fatal, fatal)

    assert any(p.startswith("fatal finding") for p in problems)


def test_compare_allows_only_the_weapon_entity_type() -> None:
    allowed = Counter({_row(V01.code, V01.severity, ".entity", "Weapon"): 1})
    other = Counter({_row(V01.code, V01.severity, ".entity", "Bogus"): 1})

    assert compare(allowed, allowed) == []
    assert any(p.startswith("fatal finding") for p in compare(other, other))


def test_baseline_has_only_names_shapes_and_counts() -> None:
    rows = json.loads(_BASELINE.read_text(encoding="utf-8"))["findings"]

    assert rows
    for row in rows:
        assert set(row) == {"code", "severity", "file_kind", "shape", "count"}
        assert row["severity"] in COUNTED_SEVERITIES
        assert row["count"] > 0
        assert "\\" not in row["shape"] and "/" not in row["shape"]
