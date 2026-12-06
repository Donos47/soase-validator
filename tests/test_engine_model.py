"""Unit tests for engine.model and engine.diagnostics."""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.model import Diagnostic, Position, Range, Severity, Span


def _diag(code: str) -> Diagnostic:
    """Build a Diagnostic with the given code."""
    rng = Range(Position(0, 0), Position(0, 1))
    return Diagnostic(Path("a.entity"), rng, Severity.ERROR, code, "msg")


def test_models_are_frozen_and_slotted() -> None:
    pos = Position(1, 2)
    with pytest.raises(dataclasses.FrozenInstanceError):
        pos.line = 3  # type: ignore[misc]
    assert not hasattr(pos, "__dict__")


def test_span_to_range_is_zero_based() -> None:
    assert Span(0, 1, 2, 3).to_range() == Range(Position(0, 1), Position(2, 3))


def test_catalogue_indexes_every_code_constant() -> None:
    assert len(dg.ALL_CODES) == 27
    assert set(dg.CODE_CATALOGUE) == {info.code for info in dg.ALL_CODES}
    assert len(dg.CODE_CATALOGUE) == len(dg.ALL_CODES)


def test_catalogue_codes_are_letter_and_two_digits() -> None:
    for code, info in dg.CODE_CATALOGUE.items():
        assert re.fullmatch(r"SOASE-[PVRCMDX]\d{2}", code)
        assert code.removeprefix("SOASE-")[0] == info.family
        assert isinstance(info.severity, Severity)


def test_make_diagnostic_uses_catalogue_severity_unless_overridden() -> None:
    rng = Range(Position(0, 0), Position(0, 1))
    found = dg.make_diagnostic(Path("a.entity"), rng, dg.R01, "msg")
    assert (found.code, found.severity) == (dg.R01.code, dg.R01.severity)
    forced = dg.make_diagnostic(Path("a.entity"), rng, dg.R01, "msg", severity=Severity.INFO)
    assert forced.severity is Severity.INFO


def test_filter_disabled_removes_only_disabled_codes() -> None:
    items = [_diag(dg.V02.code), _diag(dg.C03.code), _diag(dg.V02.code)]
    assert dg.filter_disabled(items, {dg.C03.code}) == [items[0], items[2]]
    assert dg.filter_disabled(items, []) == items
