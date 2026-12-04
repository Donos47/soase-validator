# Design Document

## Overview

Five independent changes, each reusing an existing mechanism:

1. `.window` and `.playerthemes`: two new bundled Definitions plus file registration in the Extension.
2. `.manifest`: Extension registration, and a hover popup on Manifest Entries built from the existing manifest parser and Chain lookup.
3. `.mesh`: Extension registration only. No Engine change.
4. Clickable links: hover Markdown gains a link to the file that go-to-definition already finds.
5. Research costs: a `research` settings group, one Engine module that plans and applies rewrites, a CLI command and an MCP tool.

All logic stays in the Engine. The LSP server, MCP server and CLI only translate types (architecture rules in `tech.md`).

### Evidence and verification

This design adds no shape rule. Requirements 1 and 5 need a survey before any rule is written, so their first tasks are surveys. Sources, in order: the Rebellion 1.98 Reference Root, the Known-Good Mods (Requirement 1 only, where the Reference Root does not show a shape), `reference/zombiesrus5-xml-definitions/`, the plugin jar, then these specification files. Survey notes go in `reference/` and nothing from game or mod files is copied into the repository. Where evidence is missing or contradictory, the task stops and reports.

### Design decisions

1. **One `soase` language for all new types.** `.window`, `.playerthemes`, `.manifest` and `.mesh` are added to the `extensions` list of the existing `soase` language, so the existing Grammar, the language client selector (`language: 'soase'`) and the Server see them with no new code. The Grammar is extended only if the survey shows a shape it does not color.
2. **Binary `.mesh` files need no special handling.** VS Code does not open binary files in the text editor, so a binary `.mesh` is never given to the Grammar or the Server. A task verifies this and, if it is wrong, stops and reports.
3. **No `.mesh` validation.** `.mesh` gets no Definition with an `extension` field, so `_has_rules` is false for it. Manifest reports that already concern a file (for example "unlisted in the manifest") are unchanged.
4. **New Definitions follow the existing format.** Each is a JSON file in `src/soase_validator/definitions/` whose root structure carries `extension` (lowercase, with dot), as `Registry.structure_for_extension` requires. They are written by hand from the survey. The converter is not run, and `PROVENANCE.json` gets an entry per Definition.
5. **Manifest hover reuses reference resolution.** A Manifest Entry resolves like a reference value: `ChainIndex.lookup(kind, name, file_extension)`. Only `entity.manifest` (Entity) and `skybox.manifest` (Mesh) map to a reference kind. The other manifests list file names, while `Brush`, `GalaxyDesign` and `GalaxyTemplate` kinds name values inside files, and player pictures and themes are not referenced by name. Hover therefore resolves file existence in each Layer, as `_resolves` in the manifest check does, and uses the Layer that provides the highest-priority file. This covers every manifest type with a rule.
6. **Links come from one function.** A helper builds the Markdown link target from the `Location` that go-to-definition returns, so a popup link and go-to-definition cannot disagree (Requirement 4.3).
7. **Research settings live under `research` in `soase.json`.** They follow the nesting of `manifest.*` in `config.py` and the precedence in `tech.md`. They are not added as VS Code settings, because the Requirements ask only for `soase.json`.
8. **Standardize follows `manifest sync`.** A plan object, a dry run by default, `--write` to apply, `<name>.old` backups and atomic replacement, reusing the write pattern of `manifest_apply.py`.

## Architecture

```mermaid
flowchart LR
  subgraph Extension
    PK[package.json languages] --> G[Grammar soase]
  end
  subgraph FrontEnds[Front ends]
    LSP[LSP server]
    MCP[MCP server]
    CLI[CLI]
  end
  subgraph Engine
    F[facade.Engine]
    D[definitions: window, player_themes]
    MH[manifests.manifest_hover]
    CI[chainindex.lookup]
    LK[link helper]
    CFG[config.ResearchPrefs]
    RS[research.plan and apply]
  end
  PK -. language soase .-> LSP
  LSP --> F
  MCP --> F
  CLI --> F
  F --> D
  F --> MH
  MH --> CI
  MH --> LK
  F --> RS
  RS --> CFG
```

Registration and highlighting (Requirements 1 to 3) touch only the Extension. Validation of the two new types touches only the Definitions. Hover and links (Requirements 2 and 4) touch the Engine and the LSP conversion. Research costs (Requirement 5) add one Engine module and one entry in each of the CLI and MCP front ends.

## Components and Interfaces

### Extension registration (`vscode-extension/package.json`)

The `soase` language `extensions` list gains `.window`, `.playerthemes`, `.manifest` and `.mesh`. Activation events, the Grammar binding and the language client selector are unchanged. The Grammar is checked against the surveyed shapes and extended, with its unit and property tests, only for uncolored shapes. A synthetic manifest is added to the Grammar unit test.

### Definitions for `.window` and `.playerthemes`

- `src/soase_validator/definitions/window.json` and `player_themes.json`, with root structure `extension` `.window` and `.playerthemes`.
- `.window` is one Definition per screen file, selected by the file name (case-insensitive stem). Each lists its keys with their header path. A key at a different path is an error, an absent key is a warning, and a `.window` file with no matching screen Definition is an error. Selecting a Definition by file name is a new mechanism beside `structure_for_extension`, recorded below.
- **Screen mechanism (task 3.1).** All `.window` screens are structures of the single file `window.json` (the loader reads `definitions/` flat, so one file with a structures list needs no loader change). A structure with a `screen` attribute (the file name without extension, lowercased at load) and an `extension` is a per-file Definition. `Registry.structure_for_screen(ext, name)` selects it, `Registry.has_screens(ext)` tells whether an extension has any, and `structure_for_extension` never returns a screen structure. Two structures claiming one screen give a `SOASE-D001` load warning; `screen` without `extension` is a malformed element.
- **`block` node.** A new Definition node kind `block` (`BlockDef`: name, `children`, `required`) describes a header with its own inline children, so a key is bound to its header path without a named structure per block. Only the screen walker reads it.
- **Walker.** `engine/screens.py` (`validate_screen`) is called from `validator.validate` when `Registry.has_screens` is true for the file extension, and `facade._has_rules` returns true for such extensions. It does not use `place`, the order check or the duplicate check: a key is matched against the Definition nodes of its own enclosing block only, keys may repeat and appear in any order, and the top-level `SinsArchiveVersion` of a `TXT2` file is accepted. Value shapes use `PRIMITIVE_CHECKS` (moved to `primitives.py`), which gains `String` (a terminated quoted string, empty allowed).
- **Diagnostics.** Unknown key, or a key at another header path: `SOASE-V020` (error), with the paths the screen does define it at. A block with an unknown name is reported once and not entered. A listed key or block that the file omits: `SOASE-V040` at warning severity (the one place a code is emitted below its catalogue severity), on the enclosing block header or the header line. Wrong value shape or a block where a value belongs: `SOASE-V050`. A `.window` file name with no screen Definition: new code `SOASE-V090` (error, on the header line), because no existing code names a file-level lookup failure. Every listed key carries `required: true`.
- **Known effect.** A key whose line the parser skips as `SOASE-P002` (three lines in the Reference Root) is listed from the raw line and is reported as missing next to the parser's own Diagnostic.
- `.playerThemes` is one closed Definition with the same severities.
- Content comes from the survey: key set, value shapes and counts per key in the Reference Root, then the Known-Good Mods for shapes the Reference Root lacks. If the zombiesrus5 XML Definitions contain an equivalent, it is the starting point and is cross-checked.
- `PROVENANCE.json` entry per Definition: game version, source (Reference Root or Known-Good Mod), file kind, keys, shapes, counts and a `verify` list. Mod names are recorded, mod paths are not.

### Manifest validation and hover

`validate_file` already parses and checks manifests through `manifest_check`, so no validation rule is added beyond what exists. An entry that no Layer provides is reported by the existing manifest hygiene check (`unreferenced_severity`). A task confirms that and adds a code only if it does not cover the case. A missing or unusable declared Layer keeps the existing limited-check notice.

New pure function in `engine/manifests.py`, called from `Engine.hover` when the path suffix is `.manifest`:

```python
def manifest_hover(
    text: str, position: Position, manifest: str, chain: ChainIndex | None
) -> HoverResult | None: ...
```

- It parses the text with `parse_manifest`. A `ManifestEntry` has `name`, `line` and `raw`. The name's column range is found by locating the quoted name in `raw`.
- The popup text mirrors the reference popup: the kind, the entry name and the providing Layer name, plus the overridden Layer sentence from `Resolution.overrides`. For example: Entity X.entity is provided by Layer Name.
- With no chain, there is no popup. An unresolved name gives a popup saying that no Layer provides it.

### Link helper

`link(name: str, file: Path | None) -> str` returns `[name](uri)` built with `Path.as_uri()`, or the plain name when `file` is None. It lives where both `completion.py` and `manifests.py` can import it without a cycle. The entity-reference popup (`completion.hover`) and the manifest popup both use it, and the target is the same file go-to-definition returns. `to_lsp_hover` already sends Markdown. The URI is the only place a machine path appears.

### Research settings (`engine/config.py`)

```json
{
  "research": {
    "tiers": {
      "1": {
        "baseUpgradeTime": 0.0,
        "perLevelUpgradeTime": 0.0,
        "baseCost": {"credits": 0.0, "metal": 0.0, "crystal": 0.0},
        "perLevelCostIncrease": {"credits": 0.0, "metal": 0.0, "crystal": 0.0}
      }
    }
  }
}
```

The numbers above are layout only. Real defaults, tier numbers and key spellings come from the survey and the plugin findings (Requirement 5.1). `ResolvedSettings` gains `research: ResearchPrefs`, parsed by the same helpers as `manifest.*`. An override replaces only the keys it names. `config show` lists the new settings.

### Research Engine module (`engine/research.py`)

```python
def research_plan(project: Path, prefs: ResearchPrefs, chain: Chain | None) -> ResearchPlan: ...
def research_apply(plan: ResearchPlan) -> list[BackupRecord]: ...
```

- `research_plan` is pure. It finds `.entity` files in the Project Layer only whose root structure is `ResearchSubject`, reads each subject's tier, and produces edits for the Research Cost Block lines that differ from the effective tier values. Edits are textual line replacements that keep indentation, line endings and all other content.
- `research_apply` writes with `<name>.old` backups and atomic replacement, using the same helpers as `manifest_apply`. Those helpers move to a shared private module only if reuse needs it, with no behavior change to `manifest_apply`.
- `Engine.research_plan` and `Engine.research_apply` wrap them with the usual exception handling.

### Research mismatch Diagnostic

- A new information-severity code in the validator family (`SOASE-V` plus the next free number) is added to `CODE_CATALOGUE` in `engine/diagnostics.py` and to the README Diagnostic codes table.
- The comparison lives in `engine/research.py` as one pure function that takes a parsed research subject and `ResearchPrefs` and returns the differing keys with current and configured values. `research_plan` builds its edits from it, and the validator calls it to build the Diagnostic, so the two cannot disagree.
- `validate_file` reports it for a Project Layer `.entity` whose root structure is `ResearchSubject`. It is anchored to the `Tier` line, one Diagnostic per subject, and names each differing key with its current and configured values.
- It is skipped for Reference Root and parent Layer files, for a tier with no configured value, and when the resolved settings contain a research `ConfigProblem`. `disabledCodes` already removes it.
- `validate_directory` reports it through the same path. No new CLI command, MCP tool or setting is added.

### Popups and links for every file reference

- An audit (task 13.1) lists every key of every bundled Definition whose value names a file and is not declared as a reference of the matching kind. `textureName` in `.playerThemes` is one: it is typed `String`, so it gets no popup. The `.window` screen Definitions type their brush and similar names as `String` too.
- Those keys are declared as references of the kind the audit settles, using the validation types the Engine already resolves (`REFERENCE_KINDS` in `refindex.py`). The unresolved-reference report applies only to keys whose surveyed values all resolve (Requirement 6.5).
- `completion.py` walks Definition nodes without handling `block` nodes, which is why a value inside a block produces no popup today. The change teaches its Definition walk (`_find_definition`, `_target`, `_View.block_at` and the key and value completion paths) to enter `block` nodes, sharing one descent with `screens.py` where that avoids duplication.
- Font, pipeline effect and texture animation names are file kinds: each is a new `RefKind` with a `FileReferenceRule` in `FILE_REFERENCE_RULES` (`Font` with `.font`, `PipelineEffect` with `.fx`, `TextureAnimations` with `.texanim`), using the extension handling the audit found (a pipeline effect value spells `.fx`; some texture animation values in mods are drive-letter paths, which `file_name_of` already reduces to a file name). Adding kinds checks whether the Layer cache stores kinds and bumps its format version if it does.
- Brush animation names are deferred: they are the suffix of `animation-<Name>` block headers, which `NameSource` cannot read (it reads a value inside a named block).
- `homePlanetType` resolves as `GalaxyDesign` (the `designName` of a `planetType` in the galaxy scenario definition) and the `sharedCapitalShip` keys as `Entity`, as the maintainer decided; ambiguity in the audit came from entity and mesh names sharing stems.
- `screens.validate_screen` and `validate_blocks` do not receive the `ChainIndex`, so declared references there would give popups only. They receive the lookup the same way `validator.validate` does, and check a declared reference field against it, reporting an unresolved value with the existing unresolved-reference code and severity. An empty value is not reported, as for reference fields elsewhere.
- Hover and go-to-definition then use the existing reference resolution (`_resolve_value`) and the link helper unchanged.
- Popup-only keys: a field declared with a reference validation type is always checked by the validator, so a key whose surveyed values do not all resolve needs a per-field switch. A `field` node takes an optional attribute `"unresolved": "ignore"`. `FieldDef.unresolved` carries it (the loader rejects any other value with a load warning), and both walkers (`validator._check_value` through `_Rule.unresolved`, and `screens._value`) skip the unresolved-reference report for that field while keeping the shape check. Hover, go-to-definition and completion read only the validation type, so the field still gets a popup and a link. The popup-only fields are `browseName`, `browseDescription` and `browsePictureName` in `.galaxy`, `alternateGroup` in `.sounddata` and `textureAnimationName` in `.particle`; every other declared key reports unresolved names.
- Keys with no value in the Reference Root whose Known-Good Mod values all resolve (`starTextureName:2` to `:9` in `.starscapedata`, `buttonsBackdropDetail` in `.window`) are enforced, by the rule that every key whose surveyed values all resolve is enforced.
- `param` in `.galaxyScenarioDef` is declared `GalaxyDesign` only in the three branches that already declare it. Its other branches hold decimals and empty strings, so the audit's per-key tally mixed branches and no kind is added there.
- `completion.py` also enters a block that follows a repeated selector line (`EmitterType "Point"` followed by `EmitterContents` in `.particle`): `_View.enter` looks among the children of an active repeat, choosing the branch by the nearest preceding line of that repeat.
- Each change is recorded in `PROVENANCE.json`: `audit_corrections` entries with `verify` lists for the non-handwritten Definitions, `reference_keys` per kind for `window.json` and `player_themes.json`, and `reference_declarations_not_made` for the keys left undeclared.
### CLI and MCP

- CLI: `soase-validator research standardize <path> [--write]`. Output lists each changed file and value and ends with the dry-run hint, as `manifest sync` does.
- MCP: tool `research_standardize(path: str, write: bool = False)` returns the plan as a dict, using the `plan_to_dict` pattern, and calls the same Engine functions.

## Data Models

```python
@dataclass(frozen=True, slots=True)
class ResearchTierCost:
    base_upgrade_time: float
    per_level_upgrade_time: float
    base_cost: ResourceCost
    per_level_cost_increase: ResourceCost

@dataclass(frozen=True, slots=True)
class ResourceCost:
    credits: float
    metal: float
    crystal: float

@dataclass(frozen=True, slots=True)
class ResearchPrefs:
    tiers: Mapping[int, ResearchTierCost]

@dataclass(frozen=True, slots=True)
class ResearchEdit:
    file: Path
    line: int  # zero-based
    key: str   # for example "BaseCost.metal", used to report the value
    old: str   # whole line without its line ending
    new: str

@dataclass(frozen=True, slots=True)
class ResearchPlan:
    edits: tuple[ResearchEdit, ...]
    problems: tuple[str, ...]
```

Field names, numeric types and whether values keep their file formatting (for example `0.000000`) are fixed by the survey. A task updates this section if the survey differs. The manifest hover and link helper add no persistent data model.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system. Properties are the bridge between the requirements and machine-verifiable guarantees.*

### Property 1: Standardizing is idempotent

*For any* Project and any valid research settings, applying the plan and then planning again yields a plan with no edits.

**Validates: Requirements 5.4, 5.6**

### Property 2: Only the Project Layer is written

*For any* Chain of Layers, every edit in a research plan names a file inside the Project Layer, and no other file changes after a write.

**Validates: Requirements 5.5**

### Property 3: Standardizing changes only the cost block

*For any* research subject file, the parsed tree after applying a plan equals the original tree except for the values of the Research Cost Block keys.

**Validates: Requirements 5.4**

### Property 4: Front ends agree on the plan

*For any* Project and settings, the CLI plan and the MCP tool plan contain the same edits.

**Validates: Requirements 5.8**

### Property 5: Manifest popup and go-to-definition agree

*For any* Chain and Manifest Entry, when the popup names a providing Layer, its link target is the file that go-to-definition resolves for the same name, and when the name is unresolved both show nothing to link.

**Validates: Requirements 2.4, 2.5, 4.2, 4.3**

### Property 6: Dry run writes nothing

*For any* Project, a plan without `--write` leaves every file's bytes unchanged and creates no backup.

**Validates: Requirements 5.6**

### Property 7: The Diagnostic and the Standardize Command agree

*For any* Project and valid research settings, a research subject receives the mismatch Diagnostic if and only if `research_plan` plans at least one edit for it, and after `research_apply` no subject receives it.

**Validates: Requirements 5.10, 5.14**

## Error Handling

- Invalid research settings give a `ConfigProblem`. The Standardize Command prints it, exits non-zero and writes nothing (Requirement 5.7).
- A research subject file that cannot be parsed, or whose tier has no configured value, is listed in `ResearchPlan.problems` and left untouched. The command exits non-zero when problems exist.
- A file that changed on disk between planning and writing makes `research_apply` raise `ValueError` before any write, as `manifest_apply` does.
- Backup or write failures raise `OSError` with the original file intact.
- Unexpected exceptions in `Engine.hover`, `research_plan` and `research_apply` are caught at the facade, logged to stderr and turned into no popup or `SOASE-X001`, as in `tech.md`.
- A manifest without a known kind shows no popup. An unresolved entry shows plain text, never a broken link.
- A missing evidence source stops the survey tasks and is reported. No default is chosen.

## Testing Strategy

- Python: pytest and Hypothesis as in `tech.md`, with `max_examples` of at least 100. Property tests are one file each under `tests/properties/`, tagged `# Feature: planned-enhancements, Property N: ...`.
- Unit tests per area:
  - Definitions: load with no `SOASE-D001`, real-shaped accepted examples (synthetic reproductions, not game files) and at least one rejected shape per rule.
  - Front-end parity for the two new file types, and no Definition-based Diagnostics for text `.mesh`.
  - Manifest hover: resolved, overridden in a higher Layer, unresolved, no chain, one manifest of each type.
  - Links: link equals the go-to-definition target, plain text when unresolved, no path in prose.
  - Research: defaults, partial override, invalid value, precedence, already standard, dry run, parent Layer untouched.
- Reference-dependent tests read `SOASE_REFERENCE_ROOT_REBELLION_198` and skip when absent. Known-Good Mod evidence is used only in surveys, never in tests.
- Extension: Grammar unit tests on the new shapes, the VSIX contents check, `npm run compile`, `npm run lint` and `npm run test`.
- Versioning: a minor bump of the Python package (new Definitions, settings, command, MCP tool, hover behavior) with `SERVER_VERSION` and `uv.lock` in the same commit, and a minor bump and rebuilt VSIX for the Extension.
