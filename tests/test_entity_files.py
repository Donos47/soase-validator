"""Tests that ``.entity`` files reach the validator through the Engine."""

from __future__ import annotations

from pathlib import Path

from tests.engine_helpers import make_engine

from soase_validator.engine import diagnostics as dg

MANIFEST = 'TXT\nentityNameCount 1\nentityName "Probe.entity"\n'
BAD_ENTITY = 'TXT\nentityType "Buff"\nunknownKey 1\n'


def _mod(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "mod"
    (root / "GameInfo").mkdir(parents=True)
    (root / "entity.manifest").write_text(MANIFEST, encoding="utf-8", newline="\n")
    entity = root / "GameInfo" / "Probe.entity"
    entity.write_text(BAD_ENTITY, encoding="utf-8", newline="\n")
    return root, entity


def _unknown_keys(codes: list[str]) -> int:
    return codes.count(dg.V02.code)


def test_validate_file_checks_an_entity_file(tmp_path: Path) -> None:
    _, entity = _mod(tmp_path)

    found = make_engine(tmp_path).validate_file(entity)

    assert _unknown_keys([d.code for d in found]) == 1


def test_validate_directory_includes_entity_files(tmp_path: Path) -> None:
    root, entity = _mod(tmp_path)

    results = make_engine(tmp_path).validate_directory(root)

    assert entity in results
    assert _unknown_keys([d.code for d in results[entity]]) == 1
