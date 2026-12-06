"""Drift tests that keep the Diagnostic code catalogue and its text copies equal."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from soase_validator.engine.diagnostics import ALL_CODES, CODE_CATALOGUE, SEVERITY_DESCRIPTIONS
from soase_validator.engine.model import Severity

ROOT = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve()
DIAGNOSTICS_PY = ROOT / "src" / "soase_validator" / "engine" / "diagnostics.py"

CODE_TOKEN = re.compile(r"SOASE-[A-Za-z]\d+")
TABLE_ROW = re.compile(r"^\| `(SOASE-[A-Z]\d+)` \| (\w+) \| (.+) \|$")
CHANGELOG_HEADING = "## Changelog"


def _text_files() -> list[Path]:
    """Return the text files whose code mentions must match the catalogue.

    Spec documents are historical and are not scanned.
    """
    files = [
        ROOT / "README.md",
        ROOT / "vscode-extension" / "README.md",
        ROOT / "vscode-extension" / "package.json",
        ROOT / "vscode-extension" / "test" / "stub" / "stub-constants.ts",
        ROOT / "src" / "soase_validator" / "definitions" / "PROVENANCE.json",
    ]
    files.extend((ROOT / ".kiro" / "steering").glob("*.md"))
    return sorted(files)


def _python_files() -> list[Path]:
    """Return the Python files that must reference codes through the catalogue."""
    found: list[Path] = []
    for folder in ("src", "tests", "tools"):
        found.extend((ROOT / folder).rglob("*.py"))
    return sorted(found)


def _read(path: Path) -> str:
    """Read a text file as UTF-8."""
    return path.read_text(encoding="utf-8")


def _without_changelog(path: Path, text: str) -> str:
    """Drop the changelog, which names the old codes, from a README."""
    if path.name == "README.md":
        return text.split(CHANGELOG_HEADING, 1)[0]
    return text


def _readme_rows() -> list[tuple[str, str, str]]:
    """Return the (code, severity, title) rows of the README Diagnostic codes table."""
    rows: list[tuple[str, str, str]] = []
    for line in _read(ROOT / "README.md").splitlines():
        match = TABLE_ROW.match(line)
        if match:
            code, severity, title = match.groups()
            rows.append((code, severity, title.replace("`", "")))
    return rows


def test_catalogue_entries_are_unique_and_well_formed() -> None:
    codes = [info.code for info in ALL_CODES]
    assert len(codes) == len(set(codes))
    assert list(CODE_CATALOGUE) == codes
    for info in ALL_CODES:
        assert re.fullmatch(r"SOASE-[PVRCMDX]\d{2}", info.code)
        assert info.family == info.code.removeprefix("SOASE-")[0]
        assert info.title


def test_readme_table_equals_catalogue() -> None:
    expected = [(i.code, i.severity.name.lower(), i.title) for i in ALL_CODES]
    assert _readme_rows() == expected


@pytest.mark.parametrize("path", _text_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_text_file_mentions_only_catalogue_codes(path: Path) -> None:
    text = _without_changelog(path, _read(path))
    unknown = sorted(set(CODE_TOKEN.findall(text)) - set(CODE_CATALOGUE))
    assert not unknown, f"not catalogue codes: {unknown}"


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Return the ids of the string nodes that are docstrings."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


@pytest.mark.parametrize("path", _python_files(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_python_file_uses_the_catalogue(path: Path) -> None:
    text = _read(path)
    unknown = sorted(set(CODE_TOKEN.findall(text)) - set(CODE_CATALOGUE))
    assert not unknown, f"not catalogue codes: {unknown}"
    if path.resolve() in (THIS_FILE, DIAGNOSTICS_PY):
        return
    tree = ast.parse(text)
    docstrings = _docstring_nodes(tree)
    literals = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and CODE_TOKEN.search(node.value)
    ]
    assert not literals, f"code literal outside the catalogue at lines {literals}"


def test_every_code_has_an_explanation() -> None:
    for info in ALL_CODES:
        assert info.explanation.strip(), info.code


def test_cause_and_fix_are_absent_or_not_blank() -> None:
    for info in ALL_CODES:
        assert info.cause is None or info.cause.strip(), info.code
        assert info.fix is None or info.fix.strip(), info.code


def test_severity_descriptions_cover_every_severity() -> None:
    assert set(SEVERITY_DESCRIPTIONS) == set(Severity)
    assert all(text.strip() for text in SEVERITY_DESCRIPTIONS.values())


def test_readme_quotes_each_severity_description() -> None:
    readme = _without_changelog(ROOT / "README.md", _read(ROOT / "README.md"))
    for severity, description in SEVERITY_DESCRIPTIONS.items():
        assert f"- {severity.name.lower()}: {description}" in readme
