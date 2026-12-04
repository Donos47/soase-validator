"""Unit tests for the Font, PipelineEffect and TextureAnimation file kinds."""

from __future__ import annotations

from pathlib import Path

import pytest

from soase_validator.engine.chain import Layer
from soase_validator.engine.chainindex import ChainIndex
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.nameindex import index_names
from soase_validator.engine.refindex import (
    FILE_REFERENCE_RULES,
    InMemoryFileSystem,
    RefKind,
    build_layer_index,
    file_reference_keys,
    update_file,
)
from soase_validator.engine.validator import REFERENCE_KINDS, Found, NotFound
from soase_validator.engine.versions import GameVersion

LOW = Path("/low")
HIGH = Path("/high")

#: Kind, directory, extension, a name as written in files, a name of the wrong form.
CASES = [
    ("Font", "Font", ".font", "ButtonLabel", "ButtonLabel.font"),
    ("PipelineEffect", "PipelineEffect", ".fx", "Particle_Additive.fx", "Particle_Additive"),
    ("TextureAnimation", "TextureAnimations", ".texanim", "Sparks.texanim", "Sparks"),
]


def _layer(path: Path, name: str, kind: str) -> Layer:
    return Layer(name, path, kind, "ok")  # type: ignore[arg-type]


def _chain(fs: InMemoryFileSystem) -> ChainIndex:
    low = index_names(build_layer_index(_layer(LOW, "low", "game"), fs), fs)
    high = index_names(build_layer_index(_layer(HIGH, "high", "project"), fs), fs)
    return ChainIndex((low, high), True, {})


def _stem(name: str, extension: str) -> str:
    return name[: -len(extension)] if name.endswith(extension) else name


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_kinds_are_registered(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    assert kind in REFERENCE_KINDS
    rule = FILE_REFERENCE_RULES[RefKind(kind)]
    assert (rule.directory, rule.extensions, rule.localized) == (directory, (extension,), False)


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_name_resolves_in_the_project_and_the_highest_layer_wins(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    stem = _stem(name, extension)
    fs = InMemoryFileSystem()
    fs.add_file(LOW / directory / f"{stem}{extension}")
    fs.add_file(HIGH / directory.lower() / f"{stem.upper()}{extension}")
    chain = _chain(fs)

    resolution = chain.lookup(kind, name.lower())
    assert resolution is not None
    assert resolution.layer.name == "high"
    assert resolution.overrides is not None and resolution.overrides.name == "low"
    assert isinstance(chain.resolve(kind, name.upper(), ".window"), Found)


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_name_resolves_in_a_parent_layer(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    fs = InMemoryFileSystem()
    fs.add_file(LOW / directory / f"{_stem(name, extension)}{extension}")
    resolution = _chain(fs).lookup(kind, name)
    assert resolution is not None and resolution.layer.name == "low"


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_unknown_name_and_other_folders_do_not_resolve(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    fs = InMemoryFileSystem()
    fs.add_file(HIGH / "Mesh" / f"{_stem(name, extension)}{extension}")
    fs.add_file(HIGH / directory / f"Other{extension}")
    chain = _chain(fs)
    assert isinstance(chain.resolve(kind, name, ".window"), NotFound)
    assert chain.lookup(kind, "") is None


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_only_the_extension_form_of_the_kind_resolves(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    fs = InMemoryFileSystem()
    fs.add_file(HIGH / directory / f"{_stem(name, extension)}{extension}")
    chain = _chain(fs)
    assert isinstance(chain.resolve(kind, name, ".window"), Found)
    assert isinstance(chain.resolve(kind, wrong, ".window"), NotFound)
    assert isinstance(chain.resolve(kind, f"{name}{extension}x", ".window"), NotFound)


def test_font_stem_never_matches_a_doubled_extension() -> None:
    assert file_reference_keys("Font", "Label") == ("font/label.font",)
    assert file_reference_keys("Font", "Label.font") == ("font/label.font.font",)


def test_wrong_form_has_no_candidate_keys() -> None:
    assert file_reference_keys("PipelineEffect", "Glow") == ()
    assert file_reference_keys("PipelineEffect", "Glow.fx") == ("pipelineeffect/glow.fx",)
    assert file_reference_keys("TextureAnimation", "Glow.fx") == ()


def test_texture_animation_drive_letter_path_reduces_to_the_file_name() -> None:
    fs = InMemoryFileSystem()
    fs.add_file(HIGH / "TextureAnimations" / "Sparks.texanim")
    chain = _chain(fs)
    assert isinstance(chain.resolve("TextureAnimation", r"C:\art\Sparks.texanim"), Found)
    assert isinstance(chain.resolve("TextureAnimation", "D:/art/sparks.TEXANIM"), Found)
    assert isinstance(chain.resolve("TextureAnimation", r"C:\art\Missing.texanim"), NotFound)
    assert isinstance(chain.resolve("TextureAnimation", "art/Sparks.texanim"), NotFound)


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_incremental_update_matches_a_rebuild(
    kind: str, directory: str, extension: str, name: str, wrong: str
) -> None:
    fs = InMemoryFileSystem()
    fs.add_file(HIGH / directory / f"Existing{extension}", size=1, mtime_ns=1)
    layer = _layer(HIGH, "high", "project")
    index = build_layer_index(layer, fs)
    path = HIGH / directory / f"{_stem(name, extension)}{extension}"
    fs.add_file(path, size=2, mtime_ns=2)
    updated = update_file(index, path, fs)
    assert updated.files == build_layer_index(layer, fs).files
    assert path in updated.files.values()
    fs.remove_file(path)
    assert path not in update_file(updated, path, fs).files.values()


@pytest.mark.parametrize(("kind", "directory", "extension", "name", "wrong"), CASES)
def test_cache_refresh_picks_up_a_new_file(
    kind: str, directory: str, extension: str, name: str, wrong: str, tmp_path: Path
) -> None:
    root = tmp_path / "layer"
    root.mkdir()
    layer = _layer(root, "mod", "mod")
    fs = InMemoryFileSystem()
    fs.add_file(root / directory / f"Existing{extension}", size=1, mtime_ns=1)
    cache = LayerCache(tmp_path / "cache")
    first = cache.get_or_build(layer, GameVersion.REBELLION_198, fs)
    assert file_reference_keys(kind, name)[0] not in first.files  # type: ignore[index]

    fs.add_file(root / directory / f"{_stem(name, extension)}{extension}", size=2, mtime_ns=2)
    reloaded = LayerCache(tmp_path / "cache").get_or_build(layer, GameVersion.REBELLION_198, fs)
    keys = file_reference_keys(kind, name)
    assert keys is not None and any(key in reloaded.files for key in keys)
