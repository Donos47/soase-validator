"""Integration tests of the Engine facade over synthetic trees under ``tmp_path``."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.engine_helpers import make_engine, write_text

from soase_validator.engine import diagnostics as dg
from soase_validator.engine import facade as facade_module
from soase_validator.engine.chain import Layer
from soase_validator.engine.diagnostics import R01
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Diagnostic, Position, Range, Severity
from soase_validator.engine.refindex import FileSystem, LayerIndex
from soase_validator.engine.registry import Registry, load_registry_from_texts
from soase_validator.engine.versions import GameVersion

BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "{name}"\n'
ENTITY_STUB = 'TXT2\nSinsArchiveVersion 194\nentityType "Stub"\n'
ENTITY_ENUMS = {"enums": [{"name": "entityType", "values": ["Stub"]}]}


def _registry() -> Registry:
    structures = [
        {
            "name": "Root",
            "extension": ".foo",
            "children": [
                {"node": "field", "name": "b", "validation": "Brush"},
                {"node": "field", "name": "e", "validation": "Entity"},
            ],
        },
        {"name": "Stub", "children": []},
    ]
    return load_registry_from_texts(
        {
            "s.json": json.dumps({"structures": structures}),
            "enums.json": json.dumps(ENTITY_ENUMS),
        }
    )


class _RecordingCache(LayerCache):
    """Layer cache that records the Game Version of every index request."""

    def __init__(self) -> None:
        super().__init__(use_disk=False)
        self.versions: list[GameVersion] = []

    def get_or_build(
        self,
        layer: Layer,
        version: GameVersion,
        fs: FileSystem | None = None,
        language: str = "en",
    ) -> LayerIndex:
        self.versions.append(version)
        return super().get_or_build(layer, version, fs, language)


def _engine(tmp_path: Path, cache: LayerCache | None = None) -> Engine:
    return make_engine(tmp_path, registry=_registry(), cache=cache)


def _config(root: Path, **settings: object) -> Path:
    return write_text(root, "soase.json", json.dumps(settings))


def _codes(found: list[Diagnostic]) -> list[str]:
    return [d.code for d in found]


def _foo(brush: str) -> str:
    return f'TXT\nb "{brush}"\n'


@pytest.fixture
def tree(tmp_path: Path) -> Callable[[], tuple[Path, Path]]:
    """Build a parent mod that defines ``ParentBrush`` and a project above it."""

    def _build() -> tuple[Path, Path]:
        parent = tmp_path / "parent"
        project = tmp_path / "project"
        write_text(parent, "Window/p.brushes", BRUSHES.format(name="ParentBrush"))
        _config(project, layers=["../parent"])
        return parent, project

    return _build


def test_parent_layer_reference_resolves_ignoring_case(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    good = write_text(project, "good.foo", _foo("parentbrush"))

    assert _engine(tmp_path).validate_file(good) == []


def test_unresolved_reference_names_its_kind_and_value(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    bad = write_text(project, "bad.foo", _foo("Gone"))

    found = _engine(tmp_path).validate_file(bad)

    assert _codes(found) == [dg.R01.code]
    assert "Gone" in found[0].message and "Brush" in found[0].message


def test_unsaved_text_is_validated_instead_of_the_file(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    engine = _engine(tmp_path)
    file = write_text(project, "a.foo", _foo("ParentBrush"))

    assert engine.validate_file(file, _foo("Gone")) != []
    assert engine.validate_file(file) == []


def test_file_outside_the_mod_roots_gets_one_warning(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    tree()
    engine = _engine(tmp_path)
    outside = write_text(tmp_path / "elsewhere", "a.foo", _foo("Gone"))

    found = engine.validate_file(outside)

    assert _codes(found) == [dg.C05.code]
    assert found[0].severity is Severity.WARNING
    assert found[0].file == outside
    assert found[0].range.start == Position(0, 0)
    assert str(outside) in found[0].message
    assert "manifest" in found[0].message and "modRoots" in found[0].message


def test_disabled_codes_hide_the_outside_warning(tmp_path: Path) -> None:
    folder = tmp_path / "loose"
    outside = write_text(folder, "a.foo", _foo("Gone"))
    _config(folder, disabledCodes=[dg.C05.code], modRoots=["other"])
    engine = _engine(tmp_path)

    assert engine.validate_file(outside) == []


def test_directory_without_any_mod_root_file_gets_one_warning(tmp_path: Path) -> None:
    folder = tmp_path / "loose"
    write_text(folder, "a.foo", _foo("Gone"))
    write_text(folder, "sub/b.foo", _foo("Gone"))
    write_text(folder, "notes.txt", "x")
    engine = _engine(tmp_path)

    results = engine.validate_directory(folder)

    assert list(results) == [folder]
    assert _codes(results[folder]) == [dg.C05.code]
    assert str(folder) in results[folder][0].message


@pytest.mark.parametrize("kind", ["empty", "unsupported-only", "unsupported-in-a-mod-root"])
def test_directory_without_supported_files_gives_nothing(tmp_path: Path, kind: str) -> None:
    folder = tmp_path / "folder"
    folder.mkdir()
    if kind != "empty":
        write_text(folder, "notes.txt", "x")
    if kind == "unsupported-in-a-mod-root":
        _config(folder)

    assert _engine(tmp_path).validate_directory(folder) == {}


def test_directory_mixing_inside_and_outside_files_skips_outside_silently(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    inside = write_text(repo, "mod/a.foo", _foo("Gone"))
    _config(repo / "mod")
    outside = write_text(repo, "loose/b.foo", _foo("Gone"))
    engine = _engine(tmp_path)

    results = engine.validate_directory(repo)

    assert set(results) == {inside}
    assert outside not in results
    assert dg.C05.code not in _codes([d for found in results.values() for d in found])


def test_directory_warning_is_hidden_by_disabled_codes(tmp_path: Path) -> None:
    folder = tmp_path / "loose"
    write_text(folder, "a.foo", _foo("Gone"))
    engine = _engine(tmp_path)
    engine.set_editor_settings({"disabledCodes": [dg.C05.code]})

    assert engine.validate_directory(folder) == {folder: []}


def test_parent_layer_files_are_not_validated(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    engine = _engine(tmp_path)
    file = write_text(parent, "Window/read-only.foo", _foo("Gone"))
    settings = engine.resolve_settings(project)

    assert _codes(engine.validate_file(file, None, settings)) == [dg.C05.code]


def test_disabled_codes_match_case_insensitively(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _config(project, disabledCodes=[dg.R01.code.lower()])
    file = write_text(project, "a.foo", _foo("Gone"))

    assert _engine(tmp_path).validate_file(file) == []


def test_disabled_codes_leave_other_codes_reported(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _config(project, disabledCodes=[dg.R01.code])
    headerless = write_text(project, "b.foo", 'b "Gone"\n')

    assert _codes(_engine(tmp_path).validate_file(headerless)) == [dg.P01.code]


def test_incomplete_chain_reports_layer_problem_and_limited_notice(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _config(project, layers=["../missing"])
    engine = _engine(tmp_path)
    file = write_text(project, "a.foo", _foo("Gone"))

    found = engine.validate_file(file)

    assert _codes(found) == [dg.C02.code, dg.C03.code]


def _manifest_project(root: Path, **settings: object) -> Path:
    _config(root, **settings)
    return write_text(root, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "gone.entity"\n')


def test_incomplete_chain_manifest_gets_limited_notice_and_no_m020(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manifest = _manifest_project(project, layers=["../missing"])
    engine = _engine(tmp_path)

    assert _codes(engine.validate_file(manifest)) == [dg.C03.code]
    assert dg.M02.code not in _codes(engine.manifest_check(project))


def test_incomplete_chain_manifest_notice_honours_suppression(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manifest = _manifest_project(
        project, layers=["../missing"], suppressLimitedReferenceNotice=True
    )
    engine = _engine(tmp_path)

    assert engine.validate_file(manifest) == []


def test_complete_chain_manifest_still_reports_m020_and_no_notice(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manifest = _manifest_project(project)
    engine = _engine(tmp_path)

    assert _codes(engine.validate_file(manifest)) == [dg.M02.code]
    assert _codes(engine.manifest_check(project)) == [dg.M02.code]


def test_incomplete_chain_manifest_plan_still_removes_stale_entry(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manifest = _manifest_project(project, layers=["../missing"])
    engine = _engine(tmp_path)

    plan = engine.manifest_plan(project, remove_stale=True)

    assert [edit.removed for edit in plan.edits] == [("gone.entity",)]
    assert plan.edits[0].manifest_path == manifest


def test_internal_error_returns_partial_diagnostics_and_logs_to_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    project = tmp_path / "project"
    _config(project)
    engine = _engine(tmp_path)
    file = write_text(project, "a.foo", 'b "Gone"\n')

    def explode(*_args: object, **_kwargs: object) -> list[Diagnostic]:
        raise RuntimeError("boom")

    monkeypatch.setattr(facade_module, "validate", explode)
    with caplog.at_level(logging.ERROR):
        found = engine.validate_file(file)

    assert _codes(found) == [dg.P01.code, dg.X01.code]
    assert "boom" not in found[-1].message
    assert any(r.exc_info for r in caplog.records)
    assert capsys.readouterr().out == ""


def test_internal_error_in_directory_validation_is_contained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    _config(project)
    write_text(project, "a.foo", _foo("x"))
    engine = _engine(tmp_path)

    def explode(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(engine, "_walk_into", explode)
    results = engine.validate_directory(project)

    assert [_codes(v) for v in results.values()] == [[dg.X01.code]]


def test_validate_directory_covers_supported_files_and_skips_hidden_directories(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    engine = _engine(tmp_path)
    good = write_text(project, "sub/good.foo", _foo("ParentBrush"))
    bad = write_text(project, "bad.foo", _foo("Gone"))
    write_text(project, "notes.txt", "not a mod file")
    write_text(project, ".git/hidden.foo", _foo("Gone"))

    results = engine.validate_directory(project)

    assert set(results) == {good, bad}
    assert results[good] == []
    assert _codes(results[bad]) == [dg.R01.code]


def test_per_folder_soase_json_gives_each_overlay_its_own_chain(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    write_text(tmp_path / "parent-a", "Window/x.brushes", BRUSHES.format(name="OnlyInA"))
    write_text(tmp_path / "parent-b", "Window/y.brushes", BRUSHES.format(name="OnlyInB"))
    _config(repo / "a", layers=["../../parent-a"])
    _config(repo / "b", layers=["../../parent-b"])
    in_a = write_text(repo, "a/one.foo", _foo("OnlyInA"))
    in_b = write_text(repo, "b/one.foo", _foo("OnlyInA"))
    engine = _engine(tmp_path)

    results = engine.validate_directory(repo)

    assert results[in_a] == []
    assert _codes(results[in_b]) == [dg.R01.code]


def test_nearest_soase_json_overrides_the_one_above_for_its_own_settings(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    _config(repo, disabledCodes=[R01.code], modRoots=["."])
    _config(repo / "inner", modRoots=["."])
    outer = write_text(repo, "outer.foo", _foo("Gone"))
    inner = write_text(repo, "inner/inner.foo", _foo("Gone"))
    engine = _engine(tmp_path)

    results = engine.validate_directory(repo)

    assert results[outer] == []
    assert _codes(results[inner]) == []
    assert engine.resolve_settings(inner).disabled_codes == frozenset({R01.code})


@pytest.fixture
def dependents(tmp_path: Path, tree: Callable[[], tuple[Path, Path]]) -> tuple[Engine, Path, Path]:
    """An engine that has validated one file depending on ``NewBrush`` and one that does not."""
    parent, project = tree()
    engine = _engine(tmp_path)
    dependent = write_text(project, "dep.foo", _foo("NewBrush"))
    unrelated = write_text(project, "other.foo", _foo("ParentBrush"))
    assert _codes(engine.validate_file(dependent)) == [dg.R01.code]
    assert engine.validate_file(unrelated) == []
    return engine, parent, dependent


def test_on_file_saved_revalidates_only_dependents_when_a_referenced_name_appears(
    dependents: tuple[Engine, Path, Path],
) -> None:
    engine, parent, dependent = dependents
    added = write_text(parent, "Window/new.brushes", BRUSHES.format(name="NewBrush"))

    assert engine.on_file_saved(added) == {dependent}
    assert engine.validate_file(dependent) == []


def test_on_file_saved_revalidates_only_dependents_when_a_referenced_name_disappears(
    dependents: tuple[Engine, Path, Path],
) -> None:
    engine, parent, dependent = dependents
    added = write_text(parent, "Window/new.brushes", BRUSHES.format(name="NewBrush"))
    engine.on_file_saved(added)
    added.unlink()

    assert engine.on_file_saved(added) == {dependent}
    assert _codes(engine.validate_file(dependent)) == [dg.R01.code]


def test_on_file_saved_ignores_changes_below_an_overriding_layer(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    write_text(project, "Window/mine.brushes", BRUSHES.format(name="Shared"))
    engine = _engine(tmp_path)
    dependent = write_text(project, "dep.foo", _foo("Shared"))
    assert engine.validate_file(dependent) == []

    changed = write_text(parent, "Window/shared.brushes", BRUSHES.format(name="Shared"))

    assert engine.on_file_saved(changed) == set()


def test_on_file_saved_for_an_unknown_path_changes_nothing(tmp_path: Path) -> None:
    engine = _engine(tmp_path)

    assert engine.on_file_saved(tmp_path / "nothing.foo") == set()


def test_on_layer_files_changed_rescans_the_layer(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    engine = _engine(tmp_path)
    dependent = write_text(project, "dep.foo", _foo("Later"))
    assert _codes(engine.validate_file(dependent)) == [dg.R01.code]

    write_text(parent, "Window/later.brushes", BRUSHES.format(name="Later"))
    layer = engine._states[next(iter(engine._states))].chain.layers[0]
    assert engine.on_layer_files_changed(layer) == {dependent}
    assert engine.validate_file(dependent) == []


def test_changing_the_game_version_rebuilds_the_indexes(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    cache = _RecordingCache()
    engine = _engine(tmp_path, cache)
    file = write_text(project, "a.foo", _foo("ParentBrush"))
    engine.validate_file(file)
    first = set(cache.versions)

    _config(project, layers=["../parent"], gameVersion=GameVersion.REBELLION_194.value)
    assert engine.validate_file(file) == []

    assert first == {GameVersion.REBELLION_198}
    assert GameVersion.REBELLION_194 in cache.versions


@pytest.fixture
def overlay_tree(tmp_path: Path) -> Path:
    """An overlay that re-declares the parent's ``Shared`` brush and adds ``Own``."""
    parent = tmp_path / "parent"
    overlay = tmp_path / "overlay"
    write_text(parent, "GameInfo/a.entity", ENTITY_STUB)
    write_text(
        parent, "GameInfo/entity.manifest", 'TXT\nentityNameCount 1\nentityName "a.entity"\n'
    )
    write_text(parent, "Window/shared.brushes", BRUSHES.format(name="Shared"))
    write_text(overlay, "Window/shared.brushes", BRUSHES.format(name="Shared"))
    write_text(overlay, "Window/own.brushes", BRUSHES.format(name="Own"))
    _config(overlay, layers=["../parent"])
    return overlay


def test_overlay_project_needs_no_manifests(tmp_path: Path, overlay_tree: Path) -> None:
    assert _engine(tmp_path).manifest_check(overlay_tree) == []


def test_overrides_are_not_reported_by_default(tmp_path: Path, overlay_tree: Path) -> None:
    assert _engine(tmp_path).validate_file(overlay_tree / "Window/shared.brushes") == []


def test_overrides_are_reported_as_info_when_enabled(tmp_path: Path, overlay_tree: Path) -> None:
    _config(overlay_tree, layers=["../parent"], reportOverrides=True)

    found = _engine(tmp_path).validate_file(overlay_tree / "Window/shared.brushes")

    assert _codes(found) == [dg.C04.code]
    assert found[0].severity is Severity.INFO
    assert "Layer parent" in found[0].message


def test_a_name_that_overrides_nothing_is_not_reported_when_enabled(
    tmp_path: Path, overlay_tree: Path
) -> None:
    _config(overlay_tree, layers=["../parent"], reportOverrides=True)

    assert _engine(tmp_path).validate_file(overlay_tree / "Window/own.brushes") == []


def test_reloading_the_configuration_applies_a_changed_override_setting(
    tmp_path: Path, overlay_tree: Path
) -> None:
    engine = _engine(tmp_path)
    shared = overlay_tree / "Window/shared.brushes"
    assert engine.validate_file(shared) == []

    _config(overlay_tree, layers=["../parent"], reportOverrides=True)
    engine.reload_configuration()

    assert _codes(engine.validate_file(shared)) == [dg.C04.code]


@pytest.fixture
def unlisted_project(tmp_path: Path) -> dict[str, Path]:
    """A project whose manifest lists ``a.entity`` but not ``b.entity``."""
    project = tmp_path / "project"
    _config(project)
    manifest = write_text(
        project, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "a.entity"\n'
    )
    write_text(project, "GameInfo/a.entity", ENTITY_STUB)
    unlisted = write_text(project, "GameInfo/b.entity", ENTITY_STUB)
    return {"project": project, "manifest": manifest, "unlisted": unlisted}


def test_manifest_check_and_validate_file_report_the_unlisted_file(
    tmp_path: Path, unlisted_project: dict[str, Path]
) -> None:
    engine = _engine(tmp_path)

    assert _codes(engine.manifest_check(unlisted_project["project"])) == [dg.M01.code]
    assert _codes(engine.validate_file(unlisted_project["unlisted"])) == [dg.M01.code]


def test_manifest_plan_adds_the_unlisted_file(
    tmp_path: Path, unlisted_project: dict[str, Path]
) -> None:
    plan = _engine(tmp_path).manifest_plan(unlisted_project["project"])

    assert [edit.added for edit in plan.edits] == [("b.entity",)]


def test_manifest_apply_backs_up_the_manifest_and_clears_the_findings(
    tmp_path: Path, unlisted_project: dict[str, Path]
) -> None:
    engine = _engine(tmp_path)
    project = unlisted_project["project"]

    records = engine.manifest_apply(engine.manifest_plan(project))

    assert [r.manifest_path for r in records] == [unlisted_project["manifest"]]
    assert records[0].backup_path.is_file()
    assert engine.manifest_check(project) == []
    assert engine.validate_file(unlisted_project["unlisted"]) == []


def test_manifest_add_edit_lists_only_the_requested_file(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _config(project)
    manifest = write_text(
        project, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "a.entity"\n'
    )
    write_text(project, "GameInfo/a.entity", ENTITY_STUB)
    first = write_text(project, "GameInfo/b.entity", ENTITY_STUB)
    write_text(project, "GameInfo/c.entity", ENTITY_STUB)
    engine = _engine(tmp_path)

    edit = engine.manifest_add_edit(first)

    assert edit is not None
    assert edit.manifest_path == manifest
    assert edit.added == ("b.entity",)
    assert edit.new_text == (
        'TXT\nentityNameCount 2\nentityName "a.entity"\nentityName "b.entity"\n'
    )
    assert manifest.read_text(encoding="utf-8") == edit.original_text


def test_manifest_add_edit_is_none_for_a_listed_file(
    tmp_path: Path, unlisted_project: dict[str, Path]
) -> None:
    listed = unlisted_project["project"] / "GameInfo" / "a.entity"

    assert _engine(tmp_path).manifest_add_edit(listed) is None


def test_manifest_add_edit_is_none_when_the_governing_manifest_is_in_a_lower_layer(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "parent"
    write_text(parent, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "a.entity"\n')
    write_text(parent, "GameInfo/a.entity", ENTITY_STUB)
    overlay = tmp_path / "overlay"
    _config(overlay, layers=["../parent"])
    added = write_text(overlay, "GameInfo/b.entity", ENTITY_STUB)
    engine = _engine(tmp_path)

    assert _codes(engine.validate_file(added)) == [dg.M01.code]
    assert engine.manifest_add_edit(added) is None


@pytest.fixture
def unlisted_entity(tmp_path: Path) -> tuple[Engine, Path]:
    """An engine and a project file that reports ``SOASE-M01`` by default."""
    project = tmp_path / "project"
    _config(project)
    unlisted = write_text(project, "GameInfo/b.entity", ENTITY_STUB)
    write_text(project, "entity.manifest", "TXT\nentityNameCount 0\n")
    engine = _engine(tmp_path)
    assert _codes(engine.validate_file(unlisted)) == [dg.M01.code]
    return engine, unlisted


def test_editor_settings_apply_to_validation_and_resolved_settings(
    unlisted_entity: tuple[Engine, Path],
) -> None:
    engine, unlisted = unlisted_entity

    engine.set_editor_settings({"disabledCodes": [dg.M01.code]})

    assert engine.validate_file(unlisted) == []
    assert engine.resolve_settings(unlisted).disabled_codes == {dg.M01.code}


def test_clearing_the_editor_settings_restores_the_findings(
    unlisted_entity: tuple[Engine, Path],
) -> None:
    engine, unlisted = unlisted_entity
    engine.set_editor_settings({"disabledCodes": [dg.M01.code]})

    engine.set_editor_settings(None)

    assert _codes(engine.validate_file(unlisted)) == [dg.M01.code]


def test_chain_layers_lists_the_project_chain(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    layers = _engine(tmp_path).chain_layers(project / "Window")

    assert [layer.path for layer in layers][-1] == project
    assert parent in [layer.path for layer in layers]


def test_validate_directory_includes_manifest_findings_for_unsupported_files(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _config(project)
    manifest = write_text(
        project, "entity.manifest", 'TXT\nentityNameCount 5\nentityName "a.entity"\n'
    )
    unlisted = write_text(project, "GameInfo/b.entity", ENTITY_STUB)
    write_text(project, "GameInfo/a.entity", ENTITY_STUB)
    engine = _engine(tmp_path)

    results = engine.validate_directory(project)

    assert _codes(results[unlisted]) == [dg.M01.code]
    assert _codes(results[manifest]) == [dg.M03.code]


def test_entity_references_are_limited_to_files_the_governing_manifest_lists(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    _config(project)
    write_text(project, "entity.manifest", 'TXT\nentityNameCount 1\nentityName "Listed.entity"\n')
    write_text(project, "GameInfo/Listed.entity", ENTITY_STUB)
    write_text(project, "GameInfo/Unlisted.entity", ENTITY_STUB)
    engine = _engine(tmp_path)
    listed = write_text(project, "a.foo", 'TXT\ne "listed"\n')
    unlisted = write_text(project, "b.foo", 'TXT\ne "Unlisted"\n')

    assert engine.validate_file(listed) == []
    assert _codes(engine.validate_file(unlisted)) == [dg.R01.code]


def test_changing_a_manifest_invalidates_every_validated_file(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _config(project)
    manifest = write_text(project, "entity.manifest", "TXT\nentityNameCount 0\n")
    write_text(project, "GameInfo/Late.entity", ENTITY_STUB)
    engine = _engine(tmp_path)
    file = write_text(project, "a.foo", 'TXT\ne "Late"\n')
    assert _codes(engine.validate_file(file)) == [dg.R01.code]

    manifest.write_text('TXT\nentityNameCount 1\nentityName "Late.entity"\n', encoding="utf-8")

    assert engine.on_file_saved(manifest) == {file}
    assert engine.validate_file(file) == []


def test_completion_offers_names_from_the_projects_chain(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    file = write_text(project, "a.foo", "")

    items = _engine(tmp_path).complete(file, 'TXT\nb "Par"\n', Position(1, 6))

    assert [(i.label, i.detail) for i in items] == [("ParentBrush", parent.name)]


def test_definition_points_into_the_layer_that_provides_the_name(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    parent, project = tree()
    file = write_text(project, "a.foo", "")

    definition = _engine(tmp_path).definition(file, 'TXT\nb "ParentBrush"\n', Position(1, 5))

    assert definition is not None
    assert definition.file == parent / "Window" / "p.brushes"


def test_hover_describes_a_defined_key(
    tmp_path: Path, tree: Callable[[], tuple[Path, Path]]
) -> None:
    _, project = tree()
    file = write_text(project, "a.foo", "")

    assert _engine(tmp_path).hover(file, 'TXT\nb "ParentBrush"\n', Position(1, 0)) is not None


def test_entity_types_come_from_the_bundled_definitions() -> None:
    engine = Engine(env={}, layer_cache=LayerCache(use_disk=False))

    assert "Frigate" in engine.entity_types(GameVersion.REBELLION_198)


def test_field_help_is_none_for_an_unknown_field() -> None:
    engine = Engine(env={}, layer_cache=LayerCache(use_disk=False))

    assert engine.field_help("Galaxy", "no-such-field", GameVersion.REBELLION_198) is None


def test_the_bundled_definitions_load_without_warnings() -> None:
    assert Engine(env={}, layer_cache=LayerCache(use_disk=False)).load_warnings() == ()


def test_effective_config_reports_the_project_file(tmp_path: Path) -> None:
    project = tmp_path / "project"
    config_file = _config(project, reportOverrides=True)
    engine = _engine(tmp_path)

    report = engine.effective_config(project / "x.foo")

    assert report.settings.report_overrides is True
    assert report.project_files == (config_file,)


def test_diagnostic_codes_lists_the_catalogue_in_order(tmp_path: Path) -> None:
    known, unknown = Engine(env={}).diagnostic_codes(None)

    assert known == list(dg.ALL_CODES)
    assert unknown == []


def test_diagnostic_codes_matches_case_insensitively_and_reports_unknown() -> None:
    known, unknown = Engine(env={}).diagnostic_codes(
        [dg.V02.code.lower(), dg.P01.code, "NOT-A-CODE"]
    )

    assert [info.code for info in known] == [dg.P01.code, dg.V02.code]
    assert unknown == ["NOT-A-CODE"]


def test_code_legend_holds_the_codes_present_in_catalogue_order() -> None:
    found = [
        Diagnostic(
            Path("a"), Range(Position(0, 0), Position(0, 1)), Severity.ERROR, dg.V02.code, "m"
        ),
        Diagnostic(
            Path("a"), Range(Position(0, 0), Position(0, 1)), Severity.ERROR, dg.P01.code, "m"
        ),
        Diagnostic(
            Path("b"), Range(Position(0, 0), Position(0, 1)), Severity.ERROR, dg.V02.code, "m"
        ),
    ]

    legend = Engine(env={}).code_legend(found)

    assert [info.code for info in legend] == [dg.P01.code, dg.V02.code]
    assert Engine(env={}).code_legend([]) == []
