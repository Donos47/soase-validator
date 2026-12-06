"""Hover, go-to-definition and completion inside ``block`` nodes.

The reference-typed field tests use a synthetic Definition. Key help and key
completion also run against the bundled ``.playerthemes`` and ``.window``
Definitions.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from soase_validator.engine.chain import Chain, Layer
from soase_validator.engine.chainindex import ChainIndex, build_chain_index
from soase_validator.engine.completion import (
    KIND_KEY,
    KIND_REFERENCE,
    AssistContext,
    complete,
    goto_definition,
    hover,
)
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.links import link
from soase_validator.engine.model import Position
from soase_validator.engine.registry import Registry, load_registry, load_registry_from_texts
from soase_validator.engine.versions import GameVersion

REBELLION = GameVersion.REBELLION_198
FILE = Path("Window/Some.playerThemes")

_STRUCTURES = {
    "structures": [
        {
            "name": "Blocky",
            "extension": ".playerthemes",
            "children": [
                {"node": "field", "name": "topTarget", "validation": "Entity"},
                {
                    "node": "block",
                    "name": "Icon",
                    "help": "The icon block.",
                    "children": [
                        {
                            "node": "field",
                            "name": "target",
                            "validation": "Entity",
                            "help": "Pick.",
                        },
                        {"node": "field", "name": "width", "validation": "Integer"},
                    ],
                },
            ],
        },
        {
            "name": "Frigate",
            "children": [{"node": "field", "name": "targetEntity", "validation": "Entity"}],
        },
    ]
}
_ENUMS = {"enums": [{"name": "entityType", "values": ["Frigate"]}]}


@pytest.fixture(scope="module")
def registry() -> Registry:
    """Registry over the synthetic Definitions."""
    registry = load_registry_from_texts(
        {"s.json": json.dumps(_STRUCTURES), "enums.json": json.dumps(_ENUMS)}
    )
    assert registry.warnings == ()
    return registry


@pytest.fixture
def chain(tmp_path: Path) -> ChainIndex:
    """Index a two-Layer Chain with entities Ship and Dock in the game, Yard in the project."""
    layers = []
    for name, kind, names in (("low", "game", ["Ship", "Dock"]), ("high", "project", ["Yard"])):
        root = tmp_path / name
        (root / "GameInfo").mkdir(parents=True)
        for entity in names:
            (root / "GameInfo" / f"{entity}.entity").write_text("TXT\n", encoding="utf-8")
        layers.append(Layer(name, root, kind, "ok"))
    return build_chain_index(Chain(tuple(layers), True), REBELLION, LayerCache(use_disk=False))


def _ctx(registry: Registry, file: Path = FILE, chain: ChainIndex | None = None) -> AssistContext:
    return AssistContext(registry, REBELLION, file, chain)


def _at(text: str, line: int, needle: str) -> Position:
    """Return a position inside the first ``needle`` on a line."""
    return Position(line, text.split("\n")[line].index(needle) + 1)


_BLOCK_TEXT = 'TXT\ntopTarget "Dock"\nIcon\n\ttarget "Dock"\n\twidth 4\n'


def test_value_in_block_gives_popup_with_link_and_definition(
    registry: Registry, chain: ChainIndex
) -> None:
    pos = _at(_BLOCK_TEXT, 3, "Dock")
    ctx = _ctx(registry, chain=chain)

    location = goto_definition(_BLOCK_TEXT, pos, ctx)
    result = hover(_BLOCK_TEXT, pos, ctx)

    assert location is not None
    assert location.file.name == "Dock.entity"
    assert result is not None
    assert result.contents == (f"Entity {link('Dock', location.file)} is provided by Layer `low`.")


def test_unresolved_name_in_block_gives_no_popup(registry: Registry, chain: ChainIndex) -> None:
    text = 'TXT\nIcon\n\ttarget "Gone"\n'
    pos = _at(text, 2, "Gone")

    assert hover(text, pos, _ctx(registry, chain=chain)) is None
    assert goto_definition(text, pos, _ctx(registry, chain=chain)) is None


def test_value_outside_blocks_is_unaffected(registry: Registry, chain: ChainIndex) -> None:
    pos = _at(_BLOCK_TEXT, 1, "Dock")

    result = hover(_BLOCK_TEXT, pos, _ctx(registry, chain=chain))

    assert result is not None
    assert result.contents.startswith("Entity [Dock](")
    assert goto_definition(_BLOCK_TEXT, pos, _ctx(registry, chain=chain)) is not None


def test_entity_files_are_unaffected(registry: Registry, chain: ChainIndex) -> None:
    text = 'TXT2\nSinsArchiveVersion 194\nentityType "Frigate"\ntargetEntity "Yard"\n'
    ctx = _ctx(registry, Path("GameInfo/Ship.entity"), chain)

    location = goto_definition(text, _at(text, 3, "Yard"), ctx)
    result = hover(text, _at(text, 3, "Yard"), ctx)

    assert location is not None
    assert location.file.name == "Yard.entity"
    assert result is not None
    assert "Layer `high`" in result.contents


def test_key_help_in_block_and_on_the_header(registry: Registry) -> None:
    ctx = _ctx(registry)

    key = hover(_BLOCK_TEXT, _at(_BLOCK_TEXT, 3, "target"), ctx)
    header = hover(_BLOCK_TEXT, _at(_BLOCK_TEXT, 2, "Icon"), ctx)

    assert key is not None
    assert "**target**" in key.contents
    assert "Pick." in key.contents
    assert "- Type: Entity" in key.contents
    assert header is not None
    assert "The icon block." in header.contents
    assert "- Type: Block" in header.contents


def test_key_in_block_that_the_block_does_not_list_gives_no_hover(registry: Registry) -> None:
    text = "TXT\nIcon\n\ttopTarget 1\n"

    assert hover(text, _at(text, 2, "topTarget"), _ctx(registry)) is None


def test_value_completion_in_block_offers_chain_names(
    registry: Registry, chain: ChainIndex
) -> None:
    text = 'TXT\nIcon\n\ttarget "'
    items = complete(text, Position(2, len('\ttarget "')), _ctx(registry, chain=chain))

    assert sorted(i.label for i in items) == ["Dock", "Ship", "Yard"]
    assert {i.kind for i in items} == {KIND_REFERENCE}


def test_key_completion_in_block_offers_the_keys_of_that_block(registry: Registry) -> None:
    text = 'TXT\nIcon\n\ttarget "x"\n\t'

    items = complete(text, Position(3, 1), _ctx(registry))

    assert [i.label for i in items] == ["width"]
    assert items[0].kind == KIND_KEY


def test_bundled_player_themes_key_help_and_completion() -> None:
    registry = load_registry()
    text = 'TXT\nthemeCount 1\nIcon\n\ttextureName "t"\n\t'
    ctx = _ctx(registry)

    result = hover(text, _at(text, 3, "textureName"), ctx)
    items = complete(text, Position(4, 1), ctx)

    assert result is not None
    assert "**textureName**" in result.contents
    assert "textureName" not in [i.label for i in items]
    assert {"width", "height", "startTopLeft"} <= {i.label for i in items}


def test_bundled_window_file_picks_its_screen_definition() -> None:
    registry = load_registry()
    file = Path("Window/Achievements.window")
    text = "TXT\nachievementsList\n\titemGap 3\n\t"
    ctx = _ctx(registry, file)

    result = hover(text, _at(text, 2, "itemGap"), ctx)
    items = complete(text, Position(3, 1), ctx)

    assert result is not None
    assert "**itemGap**" in result.contents
    assert [i.label for i in items] == ["area"]


def test_window_file_without_screen_definition_has_no_hover() -> None:
    registry = load_registry()
    text = "TXT\nachievementsList\n\titemGap 3\n\t"

    ctx = _ctx(registry, Path("Window/NoSuchScreen.window"))

    assert hover(text, _at(text, 2, "itemGap"), ctx) is None


def test_window_file_without_screen_definition_has_no_completion() -> None:
    registry = load_registry()
    text = "TXT\nachievementsList\n\titemGap 3\n\t"

    assert complete(text, Position(3, 1), _ctx(registry, Path("Window/NoSuchScreen.window"))) == []
