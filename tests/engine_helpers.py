"""Shared builders for tests that run an Engine over synthetic trees under ``tmp_path``."""

from __future__ import annotations

import json
from pathlib import Path

from soase_validator.engine.facade import Engine
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.registry import Registry, load_registry_from_texts


def write_text(root: Path, relative: str, text: str) -> Path:
    """Write a UTF-8 file with LF line endings, creating its parent directories.

    Args:
        root: Directory that the relative path is under.
        relative: Path of the file below ``root``.
        text: File content.

    Returns:
        The path of the written file.
    """
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def make_engine(
    tmp_path: Path,
    *,
    registry: Registry | None = None,
    cache: LayerCache | None = None,
    user_config_path: Path | None = None,
) -> Engine:
    """Build an Engine that reads no user file, environment or disk cache.

    Args:
        tmp_path: Directory that holds the default, absent user file.
        registry: Definitions to use; the bundled Definitions when None.
        cache: Layer cache to use; a memory-only cache when None.
        user_config_path: User configuration file; an absent file under
            ``tmp_path`` when None.

    Returns:
        The Engine.
    """
    return Engine(
        user_config_path=user_config_path or tmp_path / "no-user-file.json",
        env={},
        layer_cache=LayerCache(use_disk=False) if cache is None else cache,
        registry=registry,
    )


def brush_registry() -> Registry:
    """Build Definitions with a ``.foo`` root whose ``b`` field is a Brush reference.

    Returns:
        The registry.
    """
    structures = [
        {
            "name": "Root",
            "extension": ".foo",
            "children": [{"node": "field", "name": "b", "validation": "Brush"}],
        }
    ]
    return load_registry_from_texts({"s.json": json.dumps({"structures": structures})})


def empty_registry() -> Registry:
    """Build Definitions that define no structure.

    Returns:
        The registry.
    """
    return load_registry_from_texts({"s.json": json.dumps({"structures": []})})
