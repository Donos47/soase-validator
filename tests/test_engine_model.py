"""Unit tests for the span conversion and the Diagnostic helpers."""

from __future__ import annotations

from pathlib import Path

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.model import Diagnostic, Position, Range, Severity, Span

_RANGE = Range(Position(0, 0), Position(0, 1))


def _diag(code: str) -> Diagnostic:
    """Build a Diagnostic with the given code."""
    return Diagnostic(Path("a.entity"), _RANGE, Severity.ERROR, code, "msg")


class TestSpan:
    def test_to_range_keeps_zero_based_coordinates(self) -> None:
        assert Span(0, 1, 2, 3).to_range() == Range(Position(0, 1), Position(2, 3))


class TestMakeDiagnostic:
    def test_takes_code_and_severity_from_the_catalogue(self) -> None:
        found = dg.make_diagnostic(Path("a.entity"), _RANGE, dg.R01, "msg")

        assert (found.code, found.severity) == (dg.R01.code, dg.R01.severity)

    def test_explicit_severity_overrides_the_catalogue(self) -> None:
        forced = dg.make_diagnostic(Path("a.entity"), _RANGE, dg.R01, "msg", severity=Severity.INFO)

        assert forced.severity is Severity.INFO


class TestFilterDisabled:
    def test_removes_only_the_disabled_codes(self) -> None:
        items = [_diag(dg.V02.code), _diag(dg.C03.code), _diag(dg.V02.code)]

        assert dg.filter_disabled(items, {dg.C03.code}) == [items[0], items[2]]

    def test_keeps_everything_when_nothing_is_disabled(self) -> None:
        items = [_diag(dg.V02.code), _diag(dg.C03.code)]

        assert dg.filter_disabled(items, []) == items
