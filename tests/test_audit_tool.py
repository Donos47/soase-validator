"""Unit tests for tools/audit.py using small synthetic mod trees."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from soase_validator.engine.versions import GameVersion

_TOOL = Path(__file__).resolve().parents[1] / "tools" / "audit.py"
_spec = importlib.util.spec_from_file_location("audit_tool", _TOOL)
assert _spec is not None and _spec.loader is not None
audit = importlib.util.module_from_spec(_spec)
sys.modules["audit_tool"] = audit
_spec.loader.exec_module(audit)

_VALID = 'TXT\nNumStrings 1\nStringInfo\n\tID "a"\n\tValue "b"\n'
_UNKNOWN = 'TXT\nNumStrings 1\nStringInfo\n\tID "a"\n\tValue "b"\n\tBogusKey "x"\n'


def _tree(root: Path, valid: int, unknown: int) -> Path:
    folder = root / "String"
    folder.mkdir(parents=True)
    for index in range(valid):
        (folder / f"ok{index}.str").write_text(_VALID, encoding="utf-8")
    for index in range(unknown):
        (folder / f"bad{index}.str").write_text(_UNKNOWN, encoding="utf-8")
    return root


def _audit(root: Path, threshold: int = 3) -> dict:
    return audit.run_audit(root, GameVersion.REBELLION_198, threshold)


def test_unknown_key_in_threshold_files_is_a_definition_gap(tmp_path: Path) -> None:
    report = _audit(_tree(tmp_path / "root", valid=1, unknown=3))

    gaps = [d for d in report["diagnostics"] if d["signature"] == ["key", "BogusKey"]]
    assert len(gaps) == 3
    assert {d["classification"] for d in gaps} == {audit.GAP}
    assert {d["distinct_files"] for d in gaps} == {3}
    assert report["unknown_keys"] == [
        {
            "key": "BogusKey",
            "file_count": 3,
            "examples": ["String/bad0.str", "String/bad1.str", "String/bad2.str"],
        }
    ]


def test_unknown_key_below_threshold_is_a_file_problem(tmp_path: Path) -> None:
    report = _audit(_tree(tmp_path / "root", valid=1, unknown=2))

    assert {d["classification"] for d in report["diagnostics"]} == {audit.FILE_PROBLEM}
    assert report["totals"]["by_classification"] == {audit.FILE_PROBLEM: 2}


def test_threshold_option_changes_classification(tmp_path: Path) -> None:
    report = _audit(_tree(tmp_path / "root", valid=0, unknown=2), threshold=2)

    assert {d["classification"] for d in report["diagnostics"]} == {audit.GAP}


def test_valid_tree_has_no_diagnostics_and_reports_coverage(tmp_path: Path) -> None:
    report = _audit(_tree(tmp_path / "root", valid=2, unknown=0))

    assert report["files_validated"] == 2
    assert report["totals"]["errors"] == 0
    assert report["unknown_keys"] == []
    never_seen = {(i["structure"], i["field"]) for i in report["unused_fields"]}
    assert not any(field in ("NumStrings", "StringInfo", "ID", "Value") for _, field in never_seen)
    assert report["unused_enum_values"]


def test_rejected_enum_value_is_listed_with_its_key(tmp_path: Path) -> None:
    root = tmp_path / "root"
    (root / "GameInfo").mkdir(parents=True)
    for index in range(3):
        text = 'TXT\nentityType "NotAType"\n'
        (root / "GameInfo" / f"e{index}.entity").write_text(text, encoding="utf-8")

    report = _audit(root)

    assert report["unknown_enum_values"] == [
        {
            "key": "entityType",
            "value": "NotAType",
            "file_count": 3,
            "examples": ["GameInfo/e0.entity", "GameInfo/e1.entity", "GameInfo/e2.entity"],
        }
    ]
    assert all(d["classification"] == audit.GAP for d in report["diagnostics"] if d["code"])


def test_threshold_below_one_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="threshold"):
        audit.run_audit(_tree(tmp_path / "root", 1, 0), threshold=0)


def test_write_report_creates_json_and_summary(tmp_path: Path) -> None:
    report = _audit(_tree(tmp_path / "root", valid=1, unknown=3))
    report_path, summary_path = audit.write_report(report, tmp_path / "out" / "nested")

    assert json.loads(report_path.read_text(encoding="utf-8")) == report
    summary = summary_path.read_text(encoding="utf-8")
    assert "BogusKey (3 files)" in summary
    assert "Files validated: 4" in summary


def test_main_without_reference_root_exits_with_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(audit, "find_reference_root", lambda explicit, version: None)

    code = audit.main(["--output-dir", str(tmp_path / "out")])

    assert code == 2
    assert "no Reference Root supplied" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_main_uses_environment_root_and_reports_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _tree(tmp_path / "root", valid=0, unknown=1)
    monkeypatch.setenv("SOASE_REFERENCE_ROOT_REBELLION_198", str(root))
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out"

    code = audit.main(["--output-dir", str(out), "--threshold", "1"])

    assert code == 1
    assert (out / audit.REPORT_NAME).is_file()
    assert (out / audit.SUMMARY_NAME).is_file()
    assert "Report written to" in capsys.readouterr().out


def test_main_rejects_unknown_game_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = audit.main(["--reference-root", str(tmp_path), "--game-version", "nope"])

    assert code == 2
    assert "unknown Game Version" in capsys.readouterr().err
