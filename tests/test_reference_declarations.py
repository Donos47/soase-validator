"""Reference declarations in the bundled Definitions and the ``unresolved`` attribute.

Each case writes a small real-shaped file with synthetic names, indexes a
two-Layer Chain and checks hover, go-to-definition and the unresolved-reference
report against the bundled Definitions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from soase_validator.engine import diagnostics as dg
from soase_validator.engine.chain import Chain, Layer
from soase_validator.engine.chainindex import ChainIndex, build_chain_index
from soase_validator.engine.completion import AssistContext, goto_definition, hover
from soase_validator.engine.layercache import LayerCache
from soase_validator.engine.model import Position
from soase_validator.engine.parser import parse
from soase_validator.engine.references import REFERENCE_KINDS
from soase_validator.engine.registry import (
    BlockDef,
    FieldDef,
    Node,
    Registry,
    load_registry,
    load_registry_from_texts,
)
from soase_validator.engine.validator import ValidationContext, validate
from soase_validator.engine.versions import GameVersion

REBELLION = GameVersion.REBELLION_198

_BRUSHES = 'TXT2\nSinsArchiveVersion 194\nbrushCount 1\nbrush\n\tname "KnownBrush"\n'
_STRINGS = 'TXT\nNumStrings 1\nStringInfo\n\tID "IDS_KNOWN"\n\tValue "Known"\n'
_SCENARIO = (
    "TXT2\nSinsArchiveVersion 193\n"
    'planetType\n\tdesignName "KnownDesign"\n\torbitBodyTypeCount 0\n'
    'player\n\tdesignName "KnownPlayer"\n\tinGameName "x"\n'
)
_SOUNDS = 'TXT\nnumEffects 1\neffect\n\tname "KNOWN_SOUND"\n\tfileName "x.ogg"\n'

#: Provider files of the lower Layer, by reference kind.
_PROVIDERS: dict[str, tuple[str, str]] = {
    "Brush": ("Window/ui.brushes", _BRUSHES),
    "StringInfo": ("String/English.str", _STRINGS),
    "Entity": ("GameInfo/KnownEntity.entity", "TXT\n"),
    "Font": ("Font/KnownFont.font", "TXT\n"),
    "GalaxyDesign": ("GameInfo/Scenario.galaxyScenarioDef", _SCENARIO),
    "Texture": ("Textures/KnownTexture.dds", "x"),
    "Sound": ("GameInfo/Sounds.sounddata", _SOUNDS),
    "PipelineEffect": ("PipelineEffect/KnownEffect.fx", "x"),
    "TextureAnimation": ("TextureAnimations/KnownAnim.texanim", "x"),
}
_KNOWN = {
    "Brush": "KnownBrush",
    "StringInfo": "IDS_KNOWN",
    "Entity": "KnownEntity",
    "Font": "KnownFont",
    "GalaxyDesign": "KnownDesign",
    "Texture": "KnownTexture.tga",
    "Sound": "KNOWN_SOUND",
    "PipelineEffect": "KnownEffect.fx",
    "TextureAnimation": "KnownAnim.texanim",
}
_GONE = {
    "Brush": "GoneBrush",
    "StringInfo": "IDS_GONE",
    "Entity": "GoneEntity",
    "Font": "GoneFont",
    "GalaxyDesign": "GoneDesign",
    "Texture": "GoneTexture.tga",
    "Sound": "GONE_SOUND",
    "PipelineEffect": "GoneEffect.fx",
    "TextureAnimation": "GoneAnim.texanim",
}


@dataclass(frozen=True)
class _Case:
    """One declared key in a real-shaped file."""

    id: str
    file: str
    kind: str
    enforced: bool
    template: str
    extra: dict[str, str] = field(default_factory=dict)


_PARTICLE = (
    "TXT2\nSinsArchiveVersion 194\nParticleSimulation\n\tHasInfiniteLifeTime FALSE\n"
    '\tTotalLifeTime 10.000000\n\tNumEmitters 1\n\tEmitterType "Point"\n\tEmitterContents\n'
    '\t\t{key} "{value}"\n'
)
_CASES = [
    _Case(
        "constants",
        "GameplayConstants.constants",
        "GalaxyDesign",
        True,
        "TXT2\nSinsArchiveVersion 194\nGameplayConstants\n\tvictoryData\n"
        '\t\toccupationVictoryPlanetName "{value}"\n',
    ),
    _Case(
        "galaxy-home-planet",
        "Custom.galaxy",
        "GalaxyDesign",
        True,
        "TXT\nSinsArchiveVersion 193\nuseRandomGenerator TRUE\nrandomizerParams\n"
        '\tplayerParams\n\t\thomePlanetType "{value}"\n',
    ),
    _Case(
        "galaxy-browse-name",
        "Custom.galaxy",
        "StringInfo",
        False,
        'TXT\nSinsArchiveVersion 193\nbrowseName "{value}"\n',
    ),
    _Case(
        "galaxy-browse-picture",
        "Custom.galaxy",
        "Texture",
        False,
        'TXT\nSinsArchiveVersion 193\nbrowsePictureName "{value}"\n',
    ),
    _Case(
        "scenario-in-game-name",
        "Scenario.galaxyScenarioDef",
        "StringInfo",
        True,
        'TXT2\nSinsArchiveVersion 193\nnpcPlayers 1\nplayer\n\tdesignName "KnownPlayer"\n'
        '\tinGameName "{value}"\n',
    ),
    _Case(
        "scenario-minor-faction",
        "Scenario.galaxyScenarioDef",
        "GalaxyDesign",
        True,
        'TXT2\nSinsArchiveVersion 193\nnpcPlayers 1\nplayer\n\tdesignName "KnownPlayer"\n'
        '\tplayerType "NPCMinorFaction"\n\tminorFactionPlayerDefName "{value}"\n',
    ),
    _Case(
        "particle-pipeline-effect",
        "Spark.particle",
        "PipelineEffect",
        True,
        _PARTICLE.replace("{key}", "PipelineEffectID"),
    ),
    _Case(
        "particle-texture-animation",
        "Spark.particle",
        "TextureAnimation",
        False,
        _PARTICLE.replace("{key}", "textureAnimationName"),
    ),
    _Case(
        "sounddata-alternate-group",
        "Effects.sounddata",
        "Sound",
        False,
        'TXT\nnumEffects 1\neffect\n\tname "Other"\n\ttype "Effect"\n\talternateGroup "{value}"\n',
    ),
    _Case(
        "starscape",
        "Stars.starscapedata",
        "Texture",
        True,
        'TXT\nstarTextureName:0 "{value}"\n',
    ),
]


def _layers(tmp_path: Path, kind: str) -> Chain:
    """Write the provider of one kind into a game Layer and add an empty project."""
    game = tmp_path / "game"
    relative, content = _PROVIDERS[kind]
    target = game / relative
    target.parent.mkdir(parents=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    project = tmp_path / "project"
    project.mkdir()
    return Chain(
        (Layer("game", game, "game", "ok"), Layer("project", project, "project", "ok")), True
    )


def _index(chain: Chain) -> ChainIndex:
    return build_chain_index(chain, REBELLION, LayerCache(use_disk=False))


def _position(text: str, name: str) -> Position:
    """Return a position inside the first quoted occurrence of a name."""
    for line, content in enumerate(text.split("\n")):
        if f'"{name}"' in content:
            return Position(line, content.index(f'"{name}"') + 2)
    raise AssertionError(name)


def _unresolved(text: str, file: Path, index: ChainIndex | None) -> list[str]:
    registry = load_registry()
    ctx = ValidationContext(registry, REBELLION, file, lookup=index) if index else None
    ctx = ctx or ValidationContext(registry, REBELLION, file)
    return [d.message for d in validate(parse(text, file), ctx) if d.code == dg.R01.code]


@pytest.mark.parametrize("case", _CASES, ids=lambda c: c.id)
def test_resolved_name_gives_popup_link_and_definition(case: _Case, tmp_path: Path) -> None:
    index = _index(_layers(tmp_path, case.kind))
    name = _KNOWN[case.kind]
    text = case.template.replace("{value}", name)
    ctx = AssistContext(load_registry(), REBELLION, Path(case.file), index)
    pos = _position(text, name)

    result = hover(text, pos, ctx)
    location = goto_definition(text, pos, ctx)

    assert result is not None
    assert result.contents.startswith(f"{case.kind} [")
    assert "is provided by Layer `game`" in result.contents
    assert location is not None
    assert str(tmp_path) in str(location.file)
    assert _unresolved(text, Path(case.file), index) == []


@pytest.mark.parametrize("case", _CASES, ids=lambda c: c.id)
def test_unresolved_name_gives_no_popup_and_is_reported_only_when_enforced(
    case: _Case, tmp_path: Path
) -> None:
    index = _index(_layers(tmp_path, case.kind))
    name = _GONE[case.kind]
    text = case.template.replace("{value}", name)
    ctx = AssistContext(load_registry(), REBELLION, Path(case.file), index)

    assert hover(text, _position(text, name), ctx) is None
    assert goto_definition(text, _position(text, name), ctx) is None
    found = _unresolved(text, Path(case.file), index)
    assert found == ([f"Unresolved {case.kind} reference '{name}'"] if case.enforced else [])


@pytest.mark.parametrize("case", _CASES, ids=lambda c: c.id)
def test_empty_value_is_not_reported(case: _Case, tmp_path: Path) -> None:
    index = _index(_layers(tmp_path, case.kind))

    assert _unresolved(case.template.replace("{value}", ""), Path(case.file), index) == []


def _walk(nodes: tuple[Node, ...]):
    for node in nodes:
        yield node
        if isinstance(node, BlockDef):
            yield from _walk(node.children)


def _render_screen(nodes: tuple[Node, ...], depth: int, target: FieldDef) -> list[str]:
    """Write nodes as file lines; only the target field carries a placeholder name."""
    lines: list[str] = []
    pad = "\t" * depth
    for node in nodes:
        if isinstance(node, BlockDef):
            lines.append(f"{pad}{node.name}")
            lines.extend(_render_screen(node.children, depth + 1, target))
        elif isinstance(node, FieldDef):
            lines.append(f"{pad}{node.name} {_screen_value(node, node is target)}")
    return lines


def _screen_value(node: FieldDef, is_target: bool) -> str:
    """Return a value of the field's shape; a reference is empty unless it is the target."""
    if is_target:
        return '"{value}"'
    if node.validation == "Position":
        count = int((node.constraint or "count=2").removeprefix("count="))
        return "[" + ", ".join(["1"] * count) + "]"
    return {"Integer": "1", "Decimal": "1", "Boolean": "TRUE", "Color": "ff00ff00"}.get(
        node.validation or "", '""'
    )


def _screen_with(registry: Registry, kind: str) -> tuple[str, str]:
    """Return a screen name and a file written from its Definition.

    The first field of the kind carries the ``{value}`` placeholder.
    """
    for sname in registry.structure_names:
        structure = registry.structure(sname)
        assert structure is not None
        if not structure.screen:
            continue
        for node in _walk(structure.children):
            if isinstance(node, FieldDef) and node.validation == kind:
                lines = _render_screen(structure.children, 0, node)
                return structure.screen, "TXT\n" + "\n".join(lines) + "\n"
    raise AssertionError(kind)


@pytest.mark.parametrize("kind", ["Brush", "StringInfo", "Entity", "Font", "GalaxyDesign"])
def test_window_screen_reference_keys(kind: str, tmp_path: Path) -> None:
    registry = load_registry()
    screen, template = _screen_with(registry, kind)
    index = _index(_layers(tmp_path, kind))
    file = Path(f"{screen}.window")
    ctx = AssistContext(registry, REBELLION, file, index)
    known, gone = _KNOWN[kind], _GONE[kind]

    resolved = template.replace("{value}", known)
    result = hover(resolved, _position(resolved, known), ctx)
    assert result is not None and "is provided by Layer `game`" in result.contents
    assert goto_definition(resolved, _position(resolved, known), ctx) is not None
    assert _unresolved(resolved, file, index) == []

    missing = template.replace("{value}", gone)
    assert hover(missing, _position(missing, gone), ctx) is None
    assert _unresolved(missing, file, index) == [f"Unresolved {kind} reference '{gone}'"]
    assert _unresolved(template.replace("{value}", ""), file, index) == []


def test_player_themes_texture_name(tmp_path: Path) -> None:
    index = _index(_layers(tmp_path, "Texture"))
    file = Path("Some.playerThemes")
    registry = load_registry()
    template = "TXT\nthemeCount 1\n" + "".join(
        f'{name}\n\ttextureName "{{value}}"\n\tstartTopLeft [0,1]\n\twidth 4\n\theight 5\n'
        "\trowItemCount 6\n\thorizontalStride 7\n\tverticalStride 8\n"
        for name in ("Icon", "IconOverlay", "Picture", "PlanetIcon")
    )
    known = template.replace("{value}", _KNOWN["Texture"])
    ctx = AssistContext(registry, REBELLION, file, index)

    result = hover(known, _position(known, _KNOWN["Texture"]), ctx)
    assert result is not None and "is provided by Layer `game`" in result.contents
    assert _unresolved(known, file, index) == []
    gone = template.replace("{value}", _GONE["Texture"])
    assert hover(gone, _position(gone, _GONE["Texture"]), ctx) is None
    assert len(_unresolved(gone, file, index)) == 4


_FLAT = {
    "structures": [
        {
            "name": "Flat",
            "extension": ".flat",
            "children": [
                {"node": "field", "name": "kept", "validation": "Entity"},
                {"node": "field", "name": "quiet", "validation": "Entity", "unresolved": "ignore"},
            ],
        }
    ]
}
_NESTED = {
    "structures": [
        {
            "name": "Nested",
            "extension": ".nested",
            "children": [
                {"node": "field", "name": "kept", "validation": "Entity"},
                {"node": "field", "name": "quiet", "validation": "Entity", "unresolved": "ignore"},
                {
                    "node": "block",
                    "name": "inner",
                    "children": [
                        {
                            "node": "field",
                            "name": "quiet",
                            "validation": "Entity",
                            "unresolved": "ignore",
                        },
                        {"node": "field", "name": "kept", "validation": "Entity"},
                    ],
                },
            ],
        }
    ]
}


def test_unresolved_attribute_is_loaded_and_validated() -> None:
    bad = json.loads(json.dumps(_FLAT))
    bad["structures"][0]["children"].append(
        {"node": "field", "name": "odd", "validation": "Entity", "unresolved": "warn"}
    )

    good = load_registry_from_texts({"s.json": json.dumps(_FLAT)})
    flawed = load_registry_from_texts({"s.json": json.dumps(bad)})

    assert good.warnings == ()
    struct = good.structure("Flat")
    assert struct is not None
    assert [getattr(n, "unresolved", None) for n in struct.children] == [None, "ignore"]
    assert [w.element for w in flawed.warnings] == ["Flat.odd"]


@pytest.mark.parametrize(
    ("definition", "file", "text", "reported"),
    [
        (
            _FLAT,
            "a.flat",
            'TXT\nkept "GoneOne"\nquiet "GoneTwo"\n',
            ["Unresolved Entity reference 'GoneOne'"],
        ),
        (
            _NESTED,
            "a.nested",
            'TXT\nkept "GoneOne"\nquiet "GoneTwo"\ninner\n\tquiet "GoneThree"\n\tkept "GoneFour"\n',
            [
                "Unresolved Entity reference 'GoneOne'",
                "Unresolved Entity reference 'GoneFour'",
            ],
        ),
    ],
    ids=["entity-walker", "block-walker"],
)
def test_unresolved_ignore_skips_only_the_unresolved_report(
    definition: dict, file: str, text: str, reported: list[str], tmp_path: Path
) -> None:
    """Both walkers skip the report, keep the shape check and keep popups."""
    registry = load_registry_from_texts({"s.json": json.dumps(definition)})
    index = _index(_layers(tmp_path, "Entity"))
    path = Path(file)
    ctx = ValidationContext(registry, REBELLION, path, lookup=index)

    messages = [d.message for d in validate(parse(text, path), ctx) if d.code == dg.R01.code]
    shape = validate(parse("TXT\nquiet 5\n", path), ctx)
    known = 'TXT\nquiet "KnownEntity"\n'
    popup = hover(
        known, _position(known, "KnownEntity"), AssistContext(registry, REBELLION, path, index)
    )

    assert messages == reported
    assert [d.code for d in shape] == [dg.V05.code]
    assert popup is not None
    assert "is provided by Layer `game`" in popup.contents


def test_kinds_declared_in_bundled_definitions_are_reference_kinds() -> None:
    registry = load_registry()
    for sname in registry.structure_names:
        structure = registry.structure(sname)
        assert structure is not None
        for node in _walk(structure.children):
            if isinstance(node, FieldDef) and node.unresolved is not None:
                assert node.validation in REFERENCE_KINDS


def test_second_repeat_of_a_particle_emitter_uses_its_own_selector(tmp_path: Path) -> None:
    index = _index(_layers(tmp_path, "PipelineEffect"))
    text = (
        "TXT2\nSinsArchiveVersion 194\nParticleSimulation\n\tNumEmitters 2\n"
        '\tEmitterType "Point"\n\tEmitterContents\n\t\tPipelineEffectID "GoneEffect.fx"\n'
        '\tEmitterType "Ring"\n\tEmitterContents\n\t\tPipelineEffectID "KnownEffect.fx"\n'
    )
    ctx = AssistContext(load_registry(), REBELLION, Path("Two.particle"), index)

    result = hover(text, _position(text, "KnownEffect.fx"), ctx)

    assert result is not None
    assert "is provided by Layer `game`" in result.contents
    assert hover(text, _position(text, "GoneEffect.fx"), ctx) is None
