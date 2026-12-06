"""Unit tests for research cost planning and applying."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from soase_validator.engine.chain import Chain, Layer
from soase_validator.engine.config import DEFAULT_RESEARCH_TIERS, ResearchPrefs
from soase_validator.engine.diagnostics import X01
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.research import (
    ResearchPlan,
    format_cost,
    research_apply,
    research_plan,
)

_STANDARD_TIER_2 = (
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
_OFF_TIER_2 = (
    "BaseUpgradeTime 90.000000",
    "PerLevelUpgradeTime 10.000000",
    "BaseCost",
    "\tcredits 1200.000000",
    "\tmetal 200.000000",
    "\tcrystal 375.000000",
    "PerLevelCostIncrease",
    "\tcredits 300.000000",
    "\tmetal 100.000000",
    "\tcrystal 100.000000",
)


def _subject(cost: tuple[str, ...], tier: str = "2", eol: str = "\n") -> str:
    lines = [
        "TXT2",
        "SinsArchiveVersion 194",
        'entityType "ResearchSubject"',
        'hudIcon "HUDICON_RESEARCHSUBJECT_EXAMPLE"',
        "researchWindowLocation",
        "\tblock 0",
        "\tpos [ 2 , 0 ]",
        'ResearchField "Diplomacy"',
        "Prerequisites",
        "\tNumResearchPrerequisites 1",
        "\tResearchPrerequisite",
        '\t\tSubject "RESEARCHSUBJECT_OTHER"',
        "\t\tLevel 1",
        "MinimumArtifactLevel -1",
        *cost,
        f"Tier {tier}",
        "MaxNumResearchLevels 1",
        "priority 1.000000",
    ]
    return eol.join(lines) + eol


def _write(root: Path, relpath: str, text: str, newline: str | None = "") -> Path:
    path = root / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline=newline) as stream:
        stream.write(text)
    return path


def _chain(parent: Path, project: Path) -> Chain:
    return Chain(
        (Layer("parent", parent, "mod", "ok"), Layer("project", project, "project", "ok")),
        True,
    )


def test_off_standard_subject_gets_eight_edits_that_change_only_value_lines(tmp_path: Path) -> None:
    original = _subject(_OFF_TIER_2)
    file = _write(tmp_path, "GameInfo/RESEARCHSUBJECT_A.entity", original)

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan.problems == ()
    assert len(plan.edits) == 8
    research_apply(plan)
    assert file.read_text(encoding="utf-8") == _subject(_STANDARD_TIER_2)


def test_crlf_bom_and_indentation_are_kept(tmp_path: Path) -> None:
    original = "\ufeff" + _subject(_OFF_TIER_2, eol="\r\n")
    file = _write(tmp_path, "a.entity", original)

    research_apply(research_plan(tmp_path, ResearchPrefs(), None))

    data = file.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    expected = "\ufeff" + _subject(_STANDARD_TIER_2, eol="\r\n")
    assert data == expected.encode("utf-8")


def test_already_standard_subject_gives_no_edits(tmp_path: Path) -> None:
    _write(tmp_path, "a.entity", _subject(_STANDARD_TIER_2))

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan == ResearchPlan((), ())


def test_only_differing_lines_are_edited(tmp_path: Path) -> None:
    cost = (*_STANDARD_TIER_2[:4], "\tmetal 0.000000", *_STANDARD_TIER_2[5:])
    _write(tmp_path, "a.entity", _subject(cost))

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert [(e.key, e.old, e.new) for e in plan.edits] == [
        ("BaseCost.metal", "\tmetal 0.000000", "\tmetal 100.000000")
    ]


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    file = _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))
    before = file.read_bytes()

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan.edits
    assert file.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.entity"]


def test_apply_writes_backup_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    file = _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))
    before = file.read_bytes()

    records = research_apply(research_plan(tmp_path, ResearchPrefs(), None))

    assert [r.manifest_path for r in records] == [file]
    assert records[0].backup_path == tmp_path / "a.entity.old"
    assert records[0].backup_path.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.entity", "a.entity.old"]


def test_second_plan_after_apply_is_empty(tmp_path: Path) -> None:
    _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))

    research_apply(research_plan(tmp_path, ResearchPrefs(), None))

    assert research_plan(tmp_path, ResearchPrefs(), None).edits == ()


def test_parent_layer_files_are_neither_planned_nor_written(tmp_path: Path) -> None:
    parent = tmp_path / "parent"
    project = tmp_path / "project"
    parent_file = _write(parent, "GameInfo/p.entity", _subject(_OFF_TIER_2))
    project_file = _write(project, "GameInfo/q.entity", _subject(_OFF_TIER_2))
    before = parent_file.read_bytes()

    plan = research_plan(project, ResearchPrefs(), _chain(parent, project))
    research_apply(plan)

    assert {edit.file for edit in plan.edits} == {project_file}
    assert parent_file.read_bytes() == before
    assert not (parent / "GameInfo" / "p.entity.old").exists()


def test_non_subject_entities_are_ignored(tmp_path: Path) -> None:
    text = 'TXT2\nSinsArchiveVersion 194\nentityType "Buff"\nBaseUpgradeTime 1.000000\nTier 2\n'
    _write(tmp_path, "b.entity", text)
    _write(tmp_path, "c.txt", _subject(_OFF_TIER_2))

    assert research_plan(tmp_path, ResearchPrefs(), None) == ResearchPlan((), ())


def test_tier_without_configured_value_is_a_problem_and_file_untouched(tmp_path: Path) -> None:
    prefs = ResearchPrefs({k: v for k, v in DEFAULT_RESEARCH_TIERS.items() if k != 2})
    file = _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))
    before = file.read_bytes()

    plan = research_plan(tmp_path, prefs, None)

    assert plan.edits == ()
    assert len(plan.problems) == 1 and "tier 2" in plan.problems[0]
    assert file.read_bytes() == before


def test_subject_with_missing_cost_line_is_a_problem_without_edits(tmp_path: Path) -> None:
    cost = tuple(line for line in _OFF_TIER_2 if "crystal 375" not in line)
    _write(tmp_path, "a.entity", _subject(cost))

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan.edits == ()
    assert len(plan.problems) == 1 and "BaseCost.crystal" in plan.problems[0]


def test_subject_without_integer_tier_is_a_problem(tmp_path: Path) -> None:
    _write(tmp_path, "a.entity", _subject(_OFF_TIER_2, tier="two"))

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan.edits == () and len(plan.problems) == 1


def test_unreadable_file_is_a_problem(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))
    original = Path.read_bytes

    def fail(self: Path) -> bytes:
        if self == file:
            raise PermissionError("denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", fail)

    plan = research_plan(tmp_path, ResearchPrefs(), None)

    assert plan.edits == () and "cannot read" in plan.problems[0]


def test_apply_refuses_a_file_changed_since_planning(tmp_path: Path) -> None:
    file = _write(tmp_path, "a.entity", _subject(_OFF_TIER_2))
    plan = research_plan(tmp_path, ResearchPrefs(), None)
    changed = file.read_text(encoding="utf-8").replace("1200.000000", "1300.000000")
    _write(tmp_path, "a.entity", changed)

    with pytest.raises(ValueError, match="changed since"):
        research_apply(plan)

    assert file.read_text(encoding="utf-8") == changed
    assert not (tmp_path / "a.entity.old").exists()


def test_non_integral_setting_is_written_with_six_fraction_digits(tmp_path: Path) -> None:
    tier = replace(DEFAULT_RESEARCH_TIERS[2], base_upgrade_time=52.5)
    prefs = ResearchPrefs({**DEFAULT_RESEARCH_TIERS, 2: tier})
    file = _write(tmp_path, "a.entity", _subject(_STANDARD_TIER_2))

    research_apply(research_plan(tmp_path, prefs, None))

    assert "BaseUpgradeTime 52.500000\n" in file.read_text(encoding="utf-8")
    assert format_cost(600) == "600.000000"


def test_engine_uses_the_project_settings_and_refuses_nothing_outside(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(
        project, "soase.json", json.dumps({"research": {"tiers": {"2": {"baseUpgradeTime": 55}}}})
    )
    file = _write(project, "GameInfo/a.entity", _subject(_STANDARD_TIER_2))
    engine = Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )

    plan = engine.research_plan(project)
    assert [(e.key, e.new) for e in plan.edits] == [
        ("BaseUpgradeTime", "BaseUpgradeTime 55.000000")
    ]
    engine.research_apply(plan)

    assert "BaseUpgradeTime 55.000000" in file.read_text(encoding="utf-8")
    assert engine.research_plan(project).edits == ()


def test_engine_turns_an_unexpected_error_into_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )

    def boom(*_args: object) -> ResearchPlan:
        raise RuntimeError("boom")

    monkeypatch.setattr("soase_validator.engine.research.research_plan", boom)

    plan = engine.research_plan(tmp_path)

    assert plan.edits == () and plan.problems[0].startswith(X01.code)


def _engine_with_settings(tmp_path: Path, settings: dict[str, object]) -> tuple[Engine, Path]:
    project = tmp_path / "project"
    _write(project, "soase.json", json.dumps(settings))
    engine = Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )
    return engine, project


def test_engine_lists_an_invalid_research_setting_by_name(tmp_path: Path) -> None:
    settings = {"research": {"tiers": {"2": {"baseUpgradeTime": "fast"}}}}
    engine, project = _engine_with_settings(tmp_path, settings)

    problems = engine.research_settings_problems(project)

    assert [problem.setting for problem in problems] == ["research.tiers.2.baseUpgradeTime"]


def test_engine_does_not_list_invalid_settings_unrelated_to_research(tmp_path: Path) -> None:
    engine, project = _engine_with_settings(tmp_path, {"numeric": 3})

    assert engine.resolve_settings(project).problems
    assert engine.research_settings_problems(project) == []
