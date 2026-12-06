"""Stable Diagnostic code catalogue and code filtering.

Every code is one module-level :class:`CodeInfo` constant that carries the
code string, family, default severity and title. Emit sites use
``X.code`` and ``X.severity``; :data:`CODE_CATALOGUE` indexes the constants
by code string. Code families: ``P`` parser, ``V`` validator, ``R``
reference, ``C`` chain/config, ``M`` manifest, ``D`` definition load, ``X``
internal.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from soase_validator.engine.model import Diagnostic, Range, Severity


@dataclass(frozen=True, slots=True)
class CodeInfo:
    """Catalogue entry for a Diagnostic code.

    Attributes:
        code: Stable code such as ``SOASE-V02``.
        severity: Default severity.
        title: Short description of the condition.
    """

    code: str
    severity: Severity
    title: str

    @property
    def family(self) -> str:
        """Return the family letter (P, V, R, C, M, D or X) of the code."""
        return self.code.removeprefix("SOASE-")[0]


P01 = CodeInfo("SOASE-P01", Severity.ERROR, "Missing or invalid file header (TXT or TXT2)")
P02 = CodeInfo("SOASE-P02", Severity.ERROR, "SinsArchiveVersion value is not an integer")
P03 = CodeInfo(
    "SOASE-P03", Severity.WARNING, "Unrecognised SinsArchiveVersion for the game version"
)
P04 = CodeInfo("SOASE-P04", Severity.ERROR, "Line could not be parsed and was skipped")
P05 = CodeInfo("SOASE-P05", Severity.WARNING, "Unterminated quoted string")
V01 = CodeInfo("SOASE-V01", Severity.ERROR, "Unknown entityType for the game version")
V02 = CodeInfo("SOASE-V02", Severity.ERROR, "Unknown key for the structure")
V03 = CodeInfo("SOASE-V03", Severity.ERROR, "Iterative count mismatch or limit exceeded")
V04 = CodeInfo("SOASE-V04", Severity.ERROR, "Required field missing")
V05 = CodeInfo("SOASE-V05", Severity.ERROR, "Invalid value for the field")
V06 = CodeInfo("SOASE-V06", Severity.ERROR, "Key out of the declared order")
V07 = CodeInfo("SOASE-V07", Severity.ERROR, "Duplicate key in a block")
V08 = CodeInfo("SOASE-V08", Severity.INFO, "Unexpected indentation")
V09 = CodeInfo("SOASE-V09", Severity.WARNING, "No screen Definition for the file name")
V10 = CodeInfo("SOASE-V10", Severity.INFO, "Research costs differ from the configured tier costs")
R01 = CodeInfo("SOASE-R01", Severity.WARNING, "Unresolved reference")
C01 = CodeInfo("SOASE-C01", Severity.WARNING, "Circular layer dependency")
C02 = CodeInfo("SOASE-C02", Severity.WARNING, "Layer missing or unusable")
C03 = CodeInfo("SOASE-C03", Severity.INFO, "Reference checks limited by missing Layers")
C04 = CodeInfo("SOASE-C04", Severity.INFO, "Project file overrides a file of a lower Layer")
C05 = CodeInfo(
    "SOASE-C05", Severity.WARNING, "File is outside every Mod Root; it was not validated"
)
M01 = CodeInfo("SOASE-M01", Severity.WARNING, "File not listed in governing manifest")
M02 = CodeInfo("SOASE-M02", Severity.ERROR, "Manifest entry matches no file in any Layer")
M03 = CodeInfo("SOASE-M03", Severity.ERROR, "Manifest count differs from the listed names")
M04 = CodeInfo("SOASE-M04", Severity.INFO, "Duplicate manifest entry")
D01 = CodeInfo("SOASE-D01", Severity.WARNING, "Definition load problem")
X01 = CodeInfo("SOASE-X01", Severity.ERROR, "Internal error; results may be partial")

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
