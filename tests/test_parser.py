"""Unit tests for the tolerant parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from soase_validator.engine.diagnostics import P01, P02, P03, P04, P05
from soase_validator.engine.parser import (
    BoolValue,
    ListValue,
    NumberValue,
    StringValue,
    format_tree,
    parse,
    read_text_file,
)
from soase_validator.engine.versions import GameVersion


def _codes(text: str, **kw) -> list[str]:
    return [d.code for d in parse(text, **kw).diagnostics]


def test_basic_values_and_positions() -> None:
    p = parse('TXT2\nSinsArchiveVersion 194\nname ""\nflag TRUE\npos [ 234 , 219 ]\nx 0.500000\n')
    assert p.header == "TXT2" and p.complete
    by_key = {n.key: n for n in p.nodes}
    assert by_key["SinsArchiveVersion"].value == NumberValue("194", 194)
    assert by_key["name"].value == StringValue("")
    assert by_key["flag"].value == BoolValue(True)
    assert isinstance(by_key["pos"].value, ListValue)
    assert [i.value for i in by_key["pos"].value.items] == [234, 219]
    assert by_key["x"].value.value == 0.5
    k = by_key["flag"].key_span
    assert (k.line, k.col, k.end_col) == (3, 0, 4)


def test_colon_key_and_mixed_indent_blocks() -> None:
    p = parse("TXT\nstar\n\tLevel:0 0.0\n\tinner\n\t\ta 1\nb 2\nblk\n  c 3\n")
    star = p.nodes[0]
    assert [c.key for c in star.children] == ["Level:0", "inner"]
    assert star.children[1].children[0].key == "a"
    assert [n.key for n in p.nodes] == ["star", "b", "blk"]
    assert p.nodes[2].children[0].key == "c"
    assert star.extent.end_line == 4


def test_missing_header_and_empty_file() -> None:
    p = parse("a 1\n")
    assert [d.code for d in p.diagnostics] == [P01.code]
    assert p.diagnostics[0].range.start.line == 0 and p.nodes[0].key == "a"
    assert _codes("") == [P01.code]


def test_unterminated_quote_and_skipped_line() -> None:
    p = parse('TXT\na "oops\nb ???\nc 1\n')
    assert _codes('TXT\na "oops\nb ???\nc 1\n') == [P05.code, P04.code]
    assert p.nodes[0].value == StringValue("oops", terminated=False)
    assert [n.key for n in p.nodes] == ["a", "c"] and not p.complete


def test_parser_diagnostics_carry_the_catalogue_severity() -> None:
    found = parse('TXT\na "oops\nb ???\n').diagnostics
    assert [(d.code, d.severity) for d in found] == [
        (P05.code, P05.severity),
        (P04.code, P04.severity),
    ]


def test_archive_version_checks() -> None:
    v198, v193 = GameVersion.REBELLION_198, GameVersion.REBELLION_193
    # Unknown number and a number newer than the project: P03.
    assert _codes("TXT2\nSinsArchiveVersion 999\n", game_version=v198) == [P03.code]
    assert _codes("TXT2\nSinsArchiveVersion 194\n", game_version=v193) == [P03.code]
    infos = parse("TXT2\nSinsArchiveVersion 999\n", game_version=v198).diagnostics
    assert infos[0].severity == P03.severity
    # Known and not newer than the project (backwards compatible): no P03.
    for n in (185, 193, 194):
        assert _codes(f"TXT2\nSinsArchiveVersion {n}\n", game_version=v198) == []
    assert _codes("TXT2\nSinsArchiveVersion 193\n", game_version=v193) == []
    # No project version: the recognition check is skipped.
    assert _codes("TXT2\nSinsArchiveVersion 999\n") == []
    d = parse("TXT2\nSinsArchiveVersion 1.5\n").diagnostics[0]
    assert d.code == P02.code and d.severity == P02.severity
    assert _codes("TXT\nSinsArchiveVersion xyz\n") == [P04.code]
    assert _codes("TXT\nversionNumber 193\n") == []
    assert _codes("TXT2\na 1\n") == []


def test_count_keys_are_ordinary_and_format_roundtrip() -> None:
    text = "TXT2\nstarCount 2\nstar\n\tpos [ 1 , 2 ]\nstar\n\tpos [ 3 , 4 ]\n"
    p = parse(text)
    assert [n.key for n in p.nodes] == ["starCount", "star", "star"]
    assert format_tree(p) == text
    assert format_tree(parse(format_tree(p))) == text


def test_read_text_file_encodings(tmp_path: Path) -> None:
    f = tmp_path / "a.entity"
    f.write_bytes(b"\xef\xbb\xbfTXT\n")
    assert read_text_file(f) == "TXT\n"
    f.write_bytes(b"TXT\n\xe9\n")
    assert read_text_file(f) == "TXT\n\xe9\n"


@pytest.mark.parametrize("header", ["BIN", "BIN2"])
def test_binary_format_header_is_ignored_without_diagnostics(header: str) -> None:
    parsed = parse(f"{header}\r\n\x00\x01 garbage line\n\tmore\n")
    assert parsed.header == header
    assert parsed.nodes == []
    assert parsed.diagnostics == []
