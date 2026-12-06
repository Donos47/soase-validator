"""Stable Diagnostic code catalogue and code filtering.

Every code is one module-level :class:`CodeInfo` constant that carries the
code string, family, default severity, title and explanation, and a cause and
fix where they are established. Emit sites use ``X.code`` and ``X.severity``;
:data:`CODE_CATALOGUE` indexes the constants by code string.
:data:`SEVERITY_DESCRIPTIONS` states what each severity means. Code families:
``P`` parser, ``V`` validator, ``R`` reference, ``C`` chain/config, ``M``
manifest, ``D`` definition load, ``X`` internal.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from soase_validator.engine.model import Diagnostic, Range, Severity

#: What each severity tells the reader about the finding.
SEVERITY_DESCRIPTIONS: dict[Severity, str] = {
    Severity.ERROR: "The game will likely crash when loading the file.",
    Severity.WARNING: "Significant, but the game will not always crash.",
    Severity.INFO: "Formatting, design deviations and style.",
}


@dataclass(frozen=True, slots=True)
class CodeInfo:
    """Catalogue entry for a Diagnostic code.

    Attributes:
        code: Stable code such as ``SOASE-V02``.
        severity: Default severity.
        title: Short description of the condition.
        explanation: What the code reports, in one or two sentences.
        cause: What produces the condition, or None when not established.
        fix: What to change to clear the finding, or None when not
            established.
    """

    code: str
    severity: Severity
    title: str
    explanation: str
    cause: str | None = None
    fix: str | None = None

    @property
    def family(self) -> str:
        """Return the family letter (P, V, R, C, M, D or X) of the code."""
        return self.code.removeprefix("SOASE-")[0]


P01 = CodeInfo(
    "SOASE-P01",
    Severity.ERROR,
    "Missing or invalid file header (TXT or TXT2)",
    "The file does not start with a TXT or TXT2 header line, so it is not read as a text mod file.",
    "The first non-blank line is neither TXT nor TXT2.",
    "Make the first non-blank line TXT or TXT2.",
)
P02 = CodeInfo(
    "SOASE-P02",
    Severity.ERROR,
    "SinsArchiveVersion value is not an integer",
    "The SinsArchiveVersion line does not hold a whole number.",
    None,
    "Write an integer after SinsArchiveVersion.",
)
P03 = CodeInfo(
    "SOASE-P03",
    Severity.WARNING,
    "Unrecognised SinsArchiveVersion for the game version",
    "The SinsArchiveVersion is not a known version, or is newer than the project's game "
    "version. The file is validated at the project's game version.",
    "The number is not a known SinsArchiveVersion, or it belongs to a game version newer "
    "than the project's.",
    "Use a SinsArchiveVersion that the project's game version supports. Latest is 194.",
)
P04 = CodeInfo(
    "SOASE-P04",
    Severity.ERROR,
    "Line could not be parsed and was skipped",
    "A line could not be read and was skipped. The rest of the file is still checked.",
    "A value must be a quoted string, TRUE or FALSE, a number, a hexadecimal token or a "
    "bracket list. A line with another value, an equals sign outside the form "
    'key = "value", or text after a closing quote cannot be parsed.',
    "Rewrite the line with one of those value shapes and nothing after a closing quote.",
)
P05 = CodeInfo(
    "SOASE-P05",
    Severity.WARNING,
    "Unterminated quoted string",
    "A quoted string has no closing quote.",
    "The value opens a quote that is not closed on the same line.",
    "Add the closing quote.",
)
V01 = CodeInfo(
    "SOASE-V01",
    Severity.ERROR,
    "Unknown entityType for the game version",
    "The entityType value is not an entity type defined for the project's game version, "
    "so the file is not checked against an entity structure.",
    "A misspelled entityType, or a type from a newer game version than the project's.",
    "Correct the spelling, or set the project's game version to one that has the type. "
    "describe with no structure lists the valid entityType values.",
)
V02 = CodeInfo(
    "SOASE-V02",
    Severity.ERROR,
    "Unknown key for the structure",
    "A key is not defined by the structure it appears in, or by the branch selected "
    "there. The message names the branch, or the SinsArchiveVersion, that defines it "
    "when it exists elsewhere.",
    "The key is not part of the governing structure or selected branch, or it exists only "
    "in another branch or in a newer SinsArchiveVersion.",
    "Remove or correct the key. If the message names another branch or SinsArchiveVersion, "
    "move the key there or raise the file's SinsArchiveVersion.",
)
V03 = CodeInfo(
    "SOASE-V03",
    Severity.ERROR,
    "Iterative count mismatch or limit exceeded",
    "The count line of a counted list differs from the number of entries after it, "
    "exceeds the limit, or an entry has no count line before it.",
    "Entries were added or removed without updating the count line, often after copying or "
    "deleting a block.",
    "Make the count equal to the number of entries, within the limit.",
)
V04 = CodeInfo(
    "SOASE-V04",
    Severity.ERROR,
    "Required field missing",
    "A key that the structure requires is missing. The finding names the key and the "
    "block. A file with no entityType, or a TXT2 file with no SinsArchiveVersion, is "
    "reported on its header line.",
    "The key was forgotten, deleted or misspelled. A misspelled key also produces V02 on the "
    "misspelled line.",
    "Add the missing key.",
)
V05 = CodeInfo(
    "SOASE-V05",
    Severity.ERROR,
    "Invalid value for the field",
    "A value does not fit its field: a primitive check failed, the value is not a member "
    "of the enumeration for the game version, or a block was found where a value belongs "
    "or the reverse.",
    "A misspelled enumeration value, a value from a newer game version, a value of the wrong "
    "type (text where a number belongs), or a block where a single value belongs.",
    "Use a value the field accepts. describe with the structure and field shows its type and "
    "allowed values.",
)
V06 = CodeInfo(
    "SOASE-V06",
    Severity.ERROR,
    "Key out of the declared order",
    "A key appears out of the order its structure declares. Only keys outside the longest "
    "in-order run are reported.",
    "A key was moved, or was added at the end of a block instead of at its declared position.",
    "Move the key to the position the message names.",
)
V07 = CodeInfo(
    "SOASE-V07",
    Severity.ERROR,
    "Duplicate key in a block",
    "A key or count line is used more often in a block than its structure allows. The "
    "message gives the line of the first use.",
    "A key was pasted twice, or two blocks were merged.",
    "Remove the repeated key.",
)
V08 = CodeInfo(
    "SOASE-V08",
    Severity.INFO,
    "Unexpected indentation",
    "A line is not at the indentation its block expects.",
    "The line was copied from a block at a different depth, or tabs and spaces are mixed.",
    "Indent the line like the line or block the message names.",
)
V09 = CodeInfo(
    "SOASE-V09",
    Severity.WARNING,
    "No screen Definition for the file name",
    "A .window file is validated per screen, and no screen Definition matches its name.",
    "The file name is not the name of a screen.",
    "Name the file after the screen it defines.",
)
V10 = CodeInfo(
    "SOASE-V10",
    Severity.INFO,
    "Research costs differ from the configured tier costs",
    "A research subject in the Project Layer has costs that differ from the configured "
    "costs of its tier.",
    "The configured research costs for the tier differ from the file.",
    "Run research standardize to apply the configured costs, or add this code to disabledCodes.",
)
R01 = CodeInfo(
    "SOASE-R01",
    Severity.WARNING,
    "Unresolved reference",
    "A name refers to an entry that no Layer of the Chain provides.",
    "The name is not provided by any configured Layer. A name from the base game is "
    "unresolved until a Reference Root provides it.",
    "Correct the name, or configure the Layer or Reference Root that provides it.",
)
C01 = CodeInfo(
    "SOASE-C01",
    Severity.WARNING,
    "Circular layer dependency",
    "The extends entries of the Layers' soase.json files lead back to a Layer already in "
    "the Chain. The repeat is ignored.",
    "A Layer's extends entry points back to a Layer already in the Chain.",
    "Remove one extends entry to break the loop.",
)
C02 = CodeInfo(
    "SOASE-C02",
    Severity.WARNING,
    "Layer missing or unusable",
    "A configured Layer, Reference Root or Layer alias cannot be used.",
    "The path does not exist or does not look like a game data directory, an alias is not "
    "defined in the user file, or a soase.json cannot be read or holds an extends value "
    "that is not a list of non-empty strings.",
    "Correct the path, alias or extends value in the configuration.",
)
C03 = CodeInfo(
    "SOASE-C03",
    Severity.INFO,
    "Reference checks limited by missing Layers",
    "A declared Layer is missing or unusable, so unresolved references are not reported "
    "for the file. The message names each such Layer.",
    "A declared Layer is missing or unusable.",
    "Make the named Layers available, or set suppressLimitedReferenceNotice to hide the notice.",
)
C04 = CodeInfo(
    "SOASE-C04",
    Severity.INFO,
    "Project file overrides a file of a lower Layer",
    "A Project file has the same relative path as a file in a lower Layer, so it overrides "
    "that file. The message names the Layer. It is reported only when reportOverrides is "
    "set.",
    "The Project has a file with the same relative path as a file in a parent Layer. This is "
    "usually intended, which is why the notice is opt-in through reportOverrides.",
)
C05 = CodeInfo(
    "SOASE-C05",
    Severity.WARNING,
    "File is outside every Mod Root; it was not validated",
    "The file, or every supported file of a directory, lies outside every Mod Root and was "
    "not validated.",
    "The file is in a folder with no manifest that is not listed in modRoots, such as a "
    "backup or work folder.",
    "Add a manifest (for example entity.manifest) to the mod folder, or set modRoots in "
    "soase.json.",
)
M01 = CodeInfo(
    "SOASE-M01",
    Severity.WARNING,
    "File not listed in governing manifest",
    "The governing manifest does not list the file, so the game does not load it.",
    "The file was added to the mod without its name being added to the manifest.",
    "Add the entry to the manifest.",
)
M02 = CodeInfo(
    "SOASE-M02",
    Severity.ERROR,
    "Manifest entry matches no file in any Layer",
    "A manifest entry names a file that no Layer holds. The severity is set by "
    "manifest.unreferencedSeverity.",
    "The file was renamed, moved or deleted, the entry is misspelled, or the file comes from "
    "a parent Layer that is not configured.",
    "Correct the entry, restore the file, or configure the Layer that provides it. Or remove "
    "the entry with manifest sync --remove-stale.",
)
M03 = CodeInfo(
    "SOASE-M03",
    Severity.ERROR,
    "Manifest count differs from the listed names",
    "The count line of a manifest differs from the number of names it lists.",
    "Names were added or removed without updating the count line.",
    "Set the count to the number of listed names.",
)
M04 = CodeInfo(
    "SOASE-M04",
    Severity.INFO,
    "Duplicate manifest entry",
    "A name is listed more than once in a manifest. The message gives the line of the first entry.",
    "The same filename was added twice in the manifest.",
    "Remove the duplicate entry.",
)
D01 = CodeInfo(
    "SOASE-D01",
    Severity.WARNING,
    "Definition load problem",
    "A Definition has a problem found when it was loaded, such as a reference to an "
    "unknown structure, a screen defined twice or a malformed constraint attribute. "
    "Loading continues.",
)
X01 = CodeInfo(
    "SOASE-X01",
    Severity.ERROR,
    "Internal error; results may be partial",
    "An unexpected internal error occurred, so the results for the file may be partial. "
    "Details are written to the log.",
)

ALL_CODES: tuple[CodeInfo, ...] = (
    P01, P02, P03, P04, P05,
    V01, V02, V03, V04, V05, V06, V07, V08, V09, V10,
    R01,
    C01, C02, C03, C04, C05,
    M01, M02, M03, M04,
    D01,
    X01,
)  # fmt: skip

CODE_CATALOGUE: dict[str, CodeInfo] = {info.code: info for info in ALL_CODES}


def make_diagnostic(
    file: Path,
    range: Range,
    info: CodeInfo,
    message: str,
    data: Mapping[str, Any] | None = None,
    severity: Severity | None = None,
) -> Diagnostic:
    """Build a Diagnostic for a catalogue code.

    Args:
        file: Path of the file the finding belongs to.
        range: Zero-based range of the offending text.
        info: Catalogue entry of the code.
        message: Human-readable message.
        data: Optional payload for quick fixes or Layer information.
        severity: Explicit severity; the catalogue severity when omitted.

    Returns:
        The Diagnostic.

    Raises:
        None.
    """
    return Diagnostic(
        file, range, info.severity if severity is None else severity, info.code, message, data
    )


def filter_disabled(
    diagnostics: Iterable[Diagnostic],
    disabled_codes: Iterable[str],
) -> list[Diagnostic]:
    """Remove Diagnostics whose code is disabled.

    Order of the remaining Diagnostics is preserved. Codes are compared
    case-insensitively.

    Args:
        diagnostics: Diagnostics to filter.
        disabled_codes: Codes to remove, such as ``SOASE-C03``.

    Returns:
        A new list containing only Diagnostics whose code is not disabled.

    Raises:
        None.
    """
    disabled = {code.upper() for code in disabled_codes}
    return [d for d in diagnostics if d.code.upper() not in disabled]
