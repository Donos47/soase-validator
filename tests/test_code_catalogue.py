"""Drift tests that keep the Diagnostic code catalogue and its text copies equal."""

from __future__ import annotations

import ast
import re
from pathlib import Path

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


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Return the ids of the string nodes that are docstrings."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def _unknown_codes(text: str) -> list[str]:
    """Return the code-shaped tokens of ``text`` that are not in the catalogue."""
    return sorted(set(CODE_TOKEN.findall(text)) - set(CODE_CATALOGUE))


def _code_literal_lines(text: str) -> list[int]:
    """Return the lines of non-docstring string literals that contain a code."""
    tree = ast.parse(text)
    docstrings = _docstring_nodes(tree)
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and CODE_TOKEN.search(node.value)
    ]


class TestCatalogueEntries:
    def test_codes_are_unique_well_formed_and_in_catalogue_order(self) -> None:
        codes = [info.code for info in ALL_CODES]

        assert len(codes) == len(set(codes))
        assert list(CODE_CATALOGUE) == codes
        assert all(re.fullmatch(r"SOASE-[PVRCMDX]\d{2}", code) for code in codes)

    def test_family_is_the_letter_after_the_prefix(self) -> None:
        assert all(info.family == info.code.removeprefix("SOASE-")[0] for info in ALL_CODES)

    def test_every_code_has_a_title_and_an_explanation(self) -> None:
        blank = [info.code for info in ALL_CODES if not info.title or not info.explanation.strip()]

        assert blank == []

    def test_cause_and_fix_are_absent_or_not_blank(self) -> None:
        blank = [
            info.code
            for info in ALL_CODES
            if (info.cause is not None and not info.cause.strip())
            or (info.fix is not None and not info.fix.strip())
        ]

        assert blank == []

    def test_severity_descriptions_cover_every_severity(self) -> None:
        assert set(SEVERITY_DESCRIPTIONS) == set(Severity)
        assert all(text.strip() for text in SEVERITY_DESCRIPTIONS.values())


class TestReadme:
    def test_code_table_equals_the_catalogue(self) -> None:
        expected = [(i.code, i.severity.name.lower(), i.title) for i in ALL_CODES]

        assert _readme_rows() == expected

    def test_quotes_each_severity_description(self) -> None:
        readme = _without_changelog(ROOT / "README.md", _read(ROOT / "README.md"))

        missing = [
            severity.name
            for severity, description in SEVERITY_DESCRIPTIONS.items()
            if f"- {severity.name.lower()}: {description}" not in readme
        ]

        assert missing == []


class TestCodeMentions:
    def test_text_files_mention_only_catalogue_codes(self) -> None:
        unknown = {
            path.relative_to(ROOT).as_posix(): codes
            for path in _text_files()
            if (codes := _unknown_codes(_without_changelog(path, _read(path))))
        }

        assert unknown == {}

    def test_python_files_mention_only_catalogue_codes(self) -> None:
        unknown = {
            path.relative_to(ROOT).as_posix(): codes
            for path in _python_files()
            if (codes := _unknown_codes(_read(path)))
        }

        assert unknown == {}

    def test_python_files_reference_codes_through_the_catalogue(self) -> None:
        exempt = (THIS_FILE, DIAGNOSTICS_PY)
        literals = {
            path.relative_to(ROOT).as_posix(): lines
            for path in _python_files()
            if path.resolve() not in exempt and (lines := _code_literal_lines(_read(path)))
        }

        assert literals == {}
