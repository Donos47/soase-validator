"""Tests for the ``research standardize`` command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soase_validator.cli.main import main
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.registry import load_registry_from_texts

_STANDARD_COST = (
    "BaseUpgradeTime 50.000000",
    "PerLevelUpgradeTime 5.000000",
    "BaseCost",
    "\tcredits 800.000000",
    "\tmetal 100.000000",
    "\tcrystal 175.000000",
    "PerLevelCostIncrease",
    "\tcredits 100.000000",
    "\tmetal 25.000000",
    "\tcrystal 25.000000",
)
_OFF_COST = tuple(
    line.replace("800.000000", "900.000000").replace("BaseUpgradeTime 50", "BaseUpgradeTime 90")
    for line in _STANDARD_COST
)


def _engine(tmp_path: Path) -> Engine:
    return Engine(
        user_config_path=tmp_path / "user" / "user.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
        registry=load_registry_from_texts({"s.json": json.dumps({"structures": []})}),
    )


def _subject(cost: tuple[str, ...], tier: str = "2") -> str:
    lines = [
        "TXT2",
        "SinsArchiveVersion 194",
        'entityType "ResearchSubject"',
        'ResearchField "Diplomacy"',
        *cost,
        f"Tier {tier}",
        "MaxNumResearchLevels 1",
    ]
    return "\n".join(lines) + "\n"


def _project(tmp_path: Path, cost: tuple[str, ...], tier: str = "2") -> Path:
    root = tmp_path / "mod"
    (root / "GameInfo").mkdir(parents=True)
    (root / "soase.json").write_text("{}", encoding="utf-8")
    (root / "GameInfo" / "RESEARCHSUBJECT_A.entity").write_text(
        _subject(cost, tier), encoding="utf-8", newline=""
    )
    return root


def test_dry_run_lists_the_changes_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, _OFF_COST)
    file = root / "GameInfo" / "RESEARCHSUBJECT_A.entity"
    before = file.read_bytes()

    code = main(["research", "standardize", str(root)], _engine(tmp_path))

    out = capsys.readouterr().out
    assert code == 0
    assert "RESEARCHSUBJECT_A.entity" in out
    assert "BaseUpgradeTime: 90.000000 -> 50.000000" in out
    assert "BaseCost.credits: 900.000000 -> 800.000000" in out
    assert out.rstrip().endswith("Dry run: nothing written. Use --write to apply.")
    assert file.read_bytes() == before
    assert not file.with_name(file.name + ".old").exists()


def test_write_applies_the_changes_and_saves_a_backup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, _OFF_COST)
    file = root / "GameInfo" / "RESEARCHSUBJECT_A.entity"
    before = file.read_bytes()

    code = main(["research", "standardize", str(root), "--write"], _engine(tmp_path))

    out = capsys.readouterr().out
    assert code == 0
    assert f"Wrote {file} (backup: {file}.old)" in out
    assert file.read_text(encoding="utf-8") == _subject(_STANDARD_COST)
    assert file.with_name(file.name + ".old").read_bytes() == before


def test_nothing_to_change_is_reported(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _project(tmp_path, _STANDARD_COST)

    code = main(["research", "standardize", str(root)], _engine(tmp_path))

    assert code == 0
    assert capsys.readouterr().out == "Research costs are standard.\n"


def test_an_invalid_setting_fails_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, _OFF_COST)
    settings = {"research": {"tiers": {"2": {"baseUpgradeTime": "fast"}}}}
    (root / "soase.json").write_text(json.dumps(settings), encoding="utf-8")
    file = root / "GameInfo" / "RESEARCHSUBJECT_A.entity"
    before = file.read_bytes()

    code = main(["research", "standardize", str(root), "--write"], _engine(tmp_path))

    captured = capsys.readouterr()
    assert code == 1
    assert "research.tiers.2.baseUpgradeTime" in captured.err
    assert captured.out == ""
    assert file.read_bytes() == before
    assert not file.with_name(file.name + ".old").exists()


def test_a_plan_problem_fails_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, _OFF_COST, tier="9")
    file = root / "GameInfo" / "RESEARCHSUBJECT_A.entity"
    before = file.read_bytes()

    code = main(["research", "standardize", str(root), "--write"], _engine(tmp_path))

    captured = capsys.readouterr()
    assert code == 1
    assert "tier 9" in captured.err
    assert file.read_bytes() == before


def test_an_invalid_unrelated_setting_does_not_block_the_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _project(tmp_path, _OFF_COST)
    (root / "soase.json").write_text(json.dumps({"numeric": 3}), encoding="utf-8")

    code = main(["research", "standardize", str(root)], _engine(tmp_path))

    out = capsys.readouterr().out
    assert code == 0
    assert "BaseCost.credits: 900.000000 -> 800.000000" in out
