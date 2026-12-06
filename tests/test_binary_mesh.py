"""Tests that a binary ``.mesh`` file passes through the Engine without effect."""

from __future__ import annotations

from pathlib import Path

import pytest

from soase_validator.engine.diagnostics import C05
from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache

BINARY_MESH = b"BIN\x00\x01\x00\x00\x00\x02\x00\x00\x00" + bytes(range(256)) * 4


def _engine(tmp_path: Path) -> Engine:
    return Engine(
        user_config_path=tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False),
    )


def test_binary_mesh_in_a_project_gives_no_diagnostics(tmp_path: Path) -> None:
    """A binary mesh in a Mod Root is not read, parsed or validated."""
    project = tmp_path / "project"
    (project / "Mesh").mkdir(parents=True)
    (project / "soase.json").write_text("{}", encoding="utf-8")
    mesh = project / "Mesh" / "Synthetic.mesh"
    mesh.write_bytes(BINARY_MESH)

    assert _engine(tmp_path).validate_file(mesh) == []


def test_binary_mesh_outside_mod_roots_gives_only_the_outside_warning(tmp_path: Path) -> None:
    """A binary mesh outside the Mod Roots gets only the existing outside-root warning."""
    mesh = tmp_path / "Synthetic.mesh"
    mesh.write_bytes(BINARY_MESH)

    found = _engine(tmp_path).validate_file(mesh)

    assert [item.code for item in found] == [C05.code]


BINARY_PARTICLES = {
    "BIN": b"BIN\r\n\x01\x00\x00\x00" + bytes(range(256)),
    "BIN2": b"BIN2\r\n\xc2\x00\x00\x00\x00\x00\x00\xa0@\x06\x00\x00\x00" + bytes(range(256)),
}


@pytest.mark.parametrize("header", sorted(BINARY_PARTICLES))
def test_binary_format_particle_in_a_project_gives_no_diagnostics(
    tmp_path: Path, header: str
) -> None:
    """A text-extension file in the binary format is ignored, not reported."""
    project = tmp_path / "project"
    (project / "Particle").mkdir(parents=True)
    (project / "soase.json").write_text("{}", encoding="utf-8")
    particle = project / "Particle" / "Synthetic.particle"
    particle.write_bytes(BINARY_PARTICLES[header])
    assert _engine(tmp_path).validate_file(particle) == []
