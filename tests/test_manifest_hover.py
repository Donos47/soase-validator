"""Unit tests for ``manifest_hover``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soase_validator.engine.chain import Layer
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.manifests import manifest_hover
from soase_validator.engine.model import Position, Range
from soase_validator.engine.refindex import LayerIndex, build_layer_index


def _write(root: Path, relpath: str, text: str = "TXT\n") -> Path:
    path = root / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _index(root: Path) -> LayerIndex:
    return build_layer_index(Layer(root.name, root, "project", "ok"))


def _manifest(count_key: str, name_key: str, name: str) -> str:
    return f'TXT\n{count_key} 1\n{name_key} "{name}"\n'


def test_resolved_name_names_the_providing_layer_and_quoted_range(tmp_path: Path) -> None:
    _write(tmp_path / "base", "GameInfo/a.entity")
    text = _manifest("entityNameCount", "entityName", "a.entity")

    result = manifest_hover("entity.manifest", text, Position(2, 14), [_index(tmp_path / "base")])

    assert result is not None
    uri = (tmp_path / "base" / "GameInfo" / "a.entity").as_uri()
    assert result.contents == f"File [a.entity]({uri}) is provided by Layer `base`."
    assert result.range == Range(Position(2, 11), Position(2, 21))


def test_name_in_higher_layer_overrides_lower_layer(tmp_path: Path) -> None:
    _write(tmp_path / "base", "GameInfo/a.entity")
    _write(tmp_path / "mod", "GameInfo/A.ENTITY")
    indexes = [_index(tmp_path / "base"), _index(tmp_path / "mod")]
    text = _manifest("entityNameCount", "entityName", "a.entity")

    result = manifest_hover("entity.manifest", text, Position(2, 12), indexes)

    assert result is not None
    uri = (tmp_path / "mod" / "GameInfo" / "A.ENTITY").as_uri()
    assert result.contents == (
        f"File [a.entity]({uri}) is provided by Layer `mod`."
        " It overrides the same name in Layer `base`."
    )


def test_unresolved_name_says_no_layer_provides_it(tmp_path: Path) -> None:
    _write(tmp_path / "base", "GameInfo/other.entity")
    text = _manifest("entityNameCount", "entityName", "gone.entity")

    result = manifest_hover("entity.manifest", text, Position(2, 12), [_index(tmp_path / "base")])

    assert result is not None
    assert result.contents == "No Layer provides `gone.entity`."


def test_unresolved_name_on_incomplete_chain_gives_no_popup(tmp_path: Path) -> None:
    _write(tmp_path / "base", "GameInfo/other.entity")
    text = _manifest("entityNameCount", "entityName", "gone.entity")

    assert (
        manifest_hover(
            "entity.manifest", text, Position(2, 12), [_index(tmp_path / "base")], complete=False
        )
        is None
    )


def test_no_chain_gives_no_popup() -> None:
    text = _manifest("entityNameCount", "entityName", "a.entity")

    assert manifest_hover("entity.manifest", text, Position(2, 12), []) is None


@pytest.mark.parametrize(
    ("manifest", "position"),
    [
        pytest.param("entity.manifest", Position(2, 3), id="on-the-key"),
        pytest.param("entity.manifest", Position(1, 15), id="on-the-count-line"),
        pytest.param("unknown.manifest", Position(2, 12), id="in-an-unknown-manifest-type"),
    ],
)
def test_position_off_the_name_gives_no_popup(
    tmp_path: Path, manifest: str, position: Position
) -> None:
    _write(tmp_path / "base", "GameInfo/a.entity")
    text = _manifest("entityNameCount", "entityName", "a.entity")

    assert manifest_hover(manifest, text, position, [_index(tmp_path / "base")]) is None


@pytest.mark.parametrize(
    ("manifest", "count_key", "name_key", "name", "file"),
    [
        ("entity.manifest", "entityNameCount", "entityName", "a.entity", "GameInfo/a.entity"),
        ("brush.manifest", "brushFileCount", "brushFile", "a.brushes", "Window/a.brushes"),
        ("galaxy.manifest", "fileCount", "fileName", "Alpha", "Galaxy/Alpha.galaxy"),
        (
            "playerPictures.manifest",
            "fileCount",
            "fileName",
            "a.playerPictures",
            "Window/a.playerPictures",
        ),
        (
            "playerThemes.manifest",
            "fileCount",
            "fileName",
            "a.playerThemes",
            "Window/a.playerThemes",
        ),
        ("skybox.manifest", "meshFileCount", "meshFileName", "Sky.mesh", "mesh/Sky.mesh"),
    ],
)
def test_every_manifest_type_resolves_by_file_existence(
    tmp_path: Path, manifest: str, count_key: str, name_key: str, name: str, file: str
) -> None:
    _write(tmp_path / "base", file)
    text = _manifest(count_key, name_key, name)
    indexes = [_index(tmp_path / "base")]

    found = manifest_hover(manifest, text, Position(2, len(name_key) + 3), indexes)
    missing = manifest_hover(
        manifest, text.replace(name, "Nope"), Position(2, len(name_key) + 3), indexes
    )

    assert found is not None
    assert (tmp_path / "base" / file).as_uri() in found.contents
    assert "is provided by Layer `base`" in found.contents
    assert missing is not None and missing.contents == "No Layer provides `Nope`."


def test_engine_hover_dispatches_manifest_files(tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(project, "soase.json", json.dumps({}))
    _write(project, "GameInfo/a.entity")
    manifest = _write(
        project, "entity.manifest", _manifest("entityNameCount", "entityName", "a.entity")
    )
    engine = Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )

    result = engine.hover(manifest, manifest.read_text(encoding="utf-8"), Position(2, 14))

    assert result is not None
    uri = (project / "GameInfo" / "a.entity").as_uri()
    assert result.contents == f"File [a.entity]({uri}) is provided by Layer `project`."


def test_link_targets_a_file_with_spaces_and_brackets_and_prose_has_no_path(
    tmp_path: Path,
) -> None:
    root = tmp_path / "my mods (x) [y]"
    file = _write(root, "GameInfo/a [b] (c).entity")
    text = _manifest("entityNameCount", "entityName", "a [b] (c).entity")

    result = manifest_hover("entity.manifest", text, Position(2, 14), [_index(root)])

    assert result is not None
    uri = file.as_uri().replace("(", "%28").replace(")", "%29")
    assert result.contents == (
        f"File [a \\[b\\] (c).entity]({uri}) is provided by Layer `{root.name}`."
    )
    prose = result.contents.replace(uri, "")
    assert "my mods" not in prose.replace(root.name, "")
