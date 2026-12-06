"""Tests for the research cost mismatch Diagnostic."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.test_research import _OFF_TIER_2, _STANDARD_TIER_2, _subject, _write

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Severity


def _engine(tmp_path: Path) -> Engine:
    return Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )


def _project(tmp_path: Path, settings: dict[str, Any] | None = None) -> Path:
    root = tmp_path / "project"
    _write(root, "soase.json", json.dumps(settings or {}))
    return root


def _mismatches(found: list[Diagnostic]) -> list[Diagnostic]:
    return [d for d in found if d.code == dg.V10.code]


def test_matching_subject_gives_nothing(tmp_path: Path) -> None:
    file = _write(_project(tmp_path), "GameInfo/a.entity", _subject(_STANDARD_TIER_2))

    assert _mismatches(_engine(tmp_path).validate_file(file)) == []


def test_one_differing_value_is_named_with_both_values(tmp_path: Path) -> None:
    cost = (_STANDARD_TIER_2[0].replace("50.000000", "55.000000"), *_STANDARD_TIER_2[1:])
    file = _write(_project(tmp_path), "GameInfo/a.entity", _subject(cost))

    found = _mismatches(_engine(tmp_path).validate_file(file))

    assert len(found) == 1
    assert found[0].severity is Severity.INFO
    assert "BaseUpgradeTime is 55.000000, configured 50.000000" in found[0].message
    assert "PerLevelUpgradeTime" not in found[0].message


def test_several_differing_values_give_one_diagnostic_naming_all(tmp_path: Path) -> None:
    file = _write(_project(tmp_path), "GameInfo/a.entity", _subject(_OFF_TIER_2))

    found = _mismatches(_engine(tmp_path).validate_file(file))

    assert len(found) == 1
    for key in (
        "BaseUpgradeTime",
        "PerLevelUpgradeTime",
        "BaseCost.credits",
        "BaseCost.metal",
        "BaseCost.crystal",
        "PerLevelCostIncrease.credits",
        "PerLevelCostIncrease.metal",
        "PerLevelCostIncrease.crystal",
    ):
        assert key in found[0].message
    assert "BaseCost.credits is 1200.000000, configured 800.000000" in found[0].message


def test_diagnostic_is_anchored_to_the_tier_line(tmp_path: Path) -> None:
    text = _subject(_OFF_TIER_2)
    file = _write(_project(tmp_path), "GameInfo/a.entity", text)

    found = _mismatches(_engine(tmp_path).validate_file(file))

    tier_line = text.split("\n").index("Tier 2")
    assert found[0].range.start.line == tier_line
    assert found[0].range.start.col == 0
    assert found[0].range.end.line == tier_line
    assert found[0].range.end.col == len("Tier 2")


def test_tier_without_a_configured_value_gives_nothing(tmp_path: Path) -> None:
    file = _write(_project(tmp_path), "GameInfo/a.entity", _subject(_OFF_TIER_2, tier="9"))

    assert _mismatches(_engine(tmp_path).validate_file(file)) == []


def test_subject_that_cannot_be_compared_gives_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path)
    text = _write(project, "a.entity", _subject(_OFF_TIER_2, tier="two"))
    broken = _subject(_OFF_TIER_2).replace("\tcrystal 375.000000", "\tcrystal lots")
    other = _write(project, "b.entity", broken)

    engine = _engine(tmp_path)

    assert _mismatches(engine.validate_file(text)) == []
    assert _mismatches(engine.validate_file(other)) == []


def test_invalid_research_setting_gives_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path, {"research": {"tiers": {"2": {"baseUpgradeTime": "slow"}}}})
    file = _write(project, "GameInfo/a.entity", _subject(_OFF_TIER_2))

    engine = _engine(tmp_path)

    assert engine.research_settings_problems(project)
    assert _mismatches(engine.validate_file(file)) == []


def test_configured_value_replaces_the_default(tmp_path: Path) -> None:
    project = _project(tmp_path, {"research": {"tiers": {"2": {"baseUpgradeTime": 55}}}})
    file = _write(project, "GameInfo/a.entity", _subject(_STANDARD_TIER_2))

    found = _mismatches(_engine(tmp_path).validate_file(file))

    assert len(found) == 1
    assert "BaseUpgradeTime is 50.000000, configured 55.000000" in found[0].message


def test_parent_layer_file_gives_nothing(tmp_path: Path) -> None:
    parent = tmp_path / "parent"
    _write(parent, "GameInfo/a.entity", _subject(_OFF_TIER_2))
    project = _project(tmp_path, {"layers": ["../parent"]})
    own = _write(project, "GameInfo/b.entity", _subject(_OFF_TIER_2))
    engine = _engine(tmp_path)

    assert len(_mismatches(engine.validate_file(own))) == 1
    results = engine.validate_directory(project)
    assert [_mismatches(found) for found in results.values()] != []
    assert all(file.is_relative_to(project) for file in results)
    assert _mismatches(engine.validate_file(parent / "GameInfo" / "a.entity")) == []


def test_reference_root_file_gives_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path, {"referenceRoots": {"rebellion-1.98": "base"}})
    file = _write(project, "base/GameInfo/a.entity", _subject(_OFF_TIER_2))
    own = _write(project, "GameInfo/own.entity", _subject(_OFF_TIER_2))
    engine = _engine(tmp_path)

    assert _mismatches(engine.validate_file(file)) == []
    assert len(_mismatches(engine.validate_file(own))) == 1


def test_disabled_code_removes_the_diagnostic(tmp_path: Path) -> None:
    project = _project(tmp_path, {"disabledCodes": [dg.V10.code]})
    file = _write(project, "GameInfo/a.entity", _subject(_OFF_TIER_2))

    assert _mismatches(_engine(tmp_path).validate_file(file)) == []


def test_validate_directory_reports_each_mismatching_subject(tmp_path: Path) -> None:
    project = _project(tmp_path)
    off = _write(project, "GameInfo/off.entity", _subject(_OFF_TIER_2))
    _write(project, "GameInfo/ok.entity", _subject(_STANDARD_TIER_2))

    results = _engine(tmp_path).validate_directory(project)

    flagged = {file for file, found in results.items() if _mismatches(found)}
    assert flagged == {off}


def test_no_diagnostic_remains_after_the_plan_is_applied(tmp_path: Path) -> None:
    project = _project(tmp_path)
    file = _write(project, "GameInfo/a.entity", _subject(_OFF_TIER_2))
    engine = _engine(tmp_path)
    assert len(_mismatches(engine.validate_file(file))) == 1

    engine.research_apply(engine.research_plan(project))

    assert _mismatches(engine.validate_file(file)) == []
