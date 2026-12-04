"""Unit tests for the Markdown link helper."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from soase_validator.engine.links import link

ROOT = Path("C:/mods") if sys.platform == "win32" else Path("/mods")


def test_link_uses_the_file_uri() -> None:
    file = ROOT / "a.entity"

    assert link("a.entity", file) == f"[a.entity]({file.as_uri()})"


def test_link_is_the_plain_name_without_a_file() -> None:
    assert link("Ship", None) == "Ship"
    assert link("a_b", None) == "a\\_b"


def test_link_is_the_plain_name_for_a_relative_path() -> None:
    assert link("Ship", Path("rel/ship.entity")) == "Ship"


@pytest.mark.parametrize("name", ["a [b]", "a`b", "a*b_c", "a<b>", "a\\b"])
def test_link_escapes_markdown_in_the_name(name: str) -> None:
    text = link(name, ROOT / "x.entity")

    assert text.startswith("[")
    assert "\\" in text
    assert text.endswith(f"({(ROOT / 'x.entity').as_uri()})")


def test_link_encodes_spaces_and_parentheses_in_the_uri() -> None:
    uri = link("n", ROOT / "my mods (x) [y]" / "n.entity").split("](", 1)[1]

    assert " " not in uri
    assert "(" not in uri.removesuffix(")")
    assert uri.endswith(")")
    assert "%20" in uri and "%28" in uri and "%29" in uri
