"""Shared helpers for tests that walk bundled Definitions and their provenance."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from soase_validator.engine.references import REFERENCE_KINDS
from soase_validator.engine.registry import BlockDef, FieldDef, Node

SAMPLE_VALUES = {
    "String": '"x"',
    "Integer": "1",
    "Decimal": "0.500000",
    "Boolean": "TRUE",
    "Color": "ff00ff00",
}


def provenance() -> dict[str, Any]:
    """Load the bundled ``PROVENANCE.json``.

    Returns:
        The parsed provenance document.
    """
    text = resources.files("soase_validator.definitions").joinpath("PROVENANCE.json")
    return json.loads(text.read_text("utf-8"))


def fields(nodes: tuple[Node, ...]) -> list[FieldDef]:
    """Collect every field below ``nodes``, descending into blocks.

    Args:
        nodes: Definition nodes.

    Returns:
        The fields in document order.
    """
    found: list[FieldDef] = []
    for node in nodes:
        if isinstance(node, BlockDef):
            found.extend(fields(node.children))
        elif isinstance(node, FieldDef):
            found.append(node)
    return found


def count_nodes(nodes: tuple[Node, ...]) -> int:
    """Count the nodes below ``nodes``, blocks included.

    Args:
        nodes: Definition nodes.

    Returns:
        The number of fields and blocks, recursively.
    """
    return sum(1 + (count_nodes(n.children) if isinstance(n, BlockDef) else 0) for n in nodes)


def sample_value(field: FieldDef) -> str:
    """Write a value that satisfies the validation of a field.

    Args:
        field: A field with a primitive or reference validation.

    Returns:
        Value text that the field accepts.
    """
    if field.validation == "Position":
        count = int((field.constraint or "count=2").removeprefix("count="))
        return "[" + ", ".join(["1"] * count) + "]"
    if field.validation in REFERENCE_KINDS:
        return '""'
    return SAMPLE_VALUES[field.validation or ""]


def render_screen(nodes: tuple[Node, ...], depth: int = 0) -> list[str]:
    """Write file lines that satisfy a screen Definition.

    Args:
        nodes: Definition nodes.
        depth: Tab indentation of the first level.

    Returns:
        One line per field or block header, children indented one level.
    """
    lines: list[str] = []
    pad = "\t" * depth
    for node in nodes:
        if isinstance(node, BlockDef):
            lines.append(f"{pad}{node.name}")
            lines.extend(render_screen(node.children, depth + 1))
        elif isinstance(node, FieldDef):
            lines.append(f"{pad}{node.name} {sample_value(node)}")
    return lines
