"""Tests that the changelog lives in one file, copied into the extension."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
EXTENSION_CHANGELOG = ROOT / "vscode-extension" / "CHANGELOG.md"
READMES = (ROOT / "README.md", ROOT / "vscode-extension" / "README.md")


def test_extension_changelog_is_a_copy_of_the_root_changelog() -> None:
    assert EXTENSION_CHANGELOG.read_bytes() == CHANGELOG.read_bytes()


def test_readmes_link_to_the_changelog_instead_of_holding_entries() -> None:
    for readme in READMES:
        text = readme.read_text(encoding="utf-8")

        assert "[CHANGELOG.md](CHANGELOG.md)" in text, readme.name
        assert "### 0." not in text, readme.name
