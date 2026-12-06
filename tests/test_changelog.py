"""Tests that the changelog lives in one file and the READMEs link to it."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
EXTENSION_README = ROOT / "vscode-extension" / "README.md"


def test_root_readme_links_to_the_changelog_instead_of_holding_entries() -> None:
    text = README.read_text(encoding="utf-8")
    assert "[CHANGELOG.md](CHANGELOG.md)" in text
    assert "### 0." not in text


def test_extension_readme_links_to_the_root_changelog_instead_of_holding_entries() -> None:
    text = EXTENSION_README.read_text(encoding="utf-8")
    assert "[CHANGELOG.md](../CHANGELOG.md)" in text
    assert "### 0." not in text


def test_extension_has_no_committed_changelog_copy() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "vscode-extension/CHANGELOG.md" in gitignore
