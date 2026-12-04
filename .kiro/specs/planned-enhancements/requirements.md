# Requirements Document

## Introduction

The README section "Future improvements" lists planned items. This specification turns them into six requirements. Each can be built independently. Every rule about a value shape, key, count or file layout must be derived from evidence before it is implemented (see the `reference-verification` rule). Anything the evidence does not settle is listed under Open Questions and is not decided here.

The README's diagnostic code review item is out of scope. The maintainer is doing it manually.

## Glossary

- **Engine, Definition, Reference Root, Layer, Diagnostic, Chain**: As defined in the specification `soase-validator`.
- **Extension**: The VS Code extension in `vscode-extension/`.
- **Server**: The `soase-validator-lsp` process.
- **New File Type**: `.window` or `.playerthemes`.
- **Manifest File**: A `*.manifest` file, already handled by `manifest check` and `manifest sync`.
- **Manifest Entry**: A line of a Manifest File that names a referenced file.
- **Known-Good Mod**: One of the community mods `Enhanced4XModRepo` and `star-wars-strike-groups`, which the maintainer has named as trustworthy evidence for a file shape the base game does not show. They are read in place; their locations are configured locally and never written into the repository.
- **Research Cost Block**: The group of research subject keys `BaseUpgradeTime`, `PerLevelUpgradeTime`, `BaseCost` (`credits`, `metal`, `crystal`) and `PerLevelCostIncrease` (`credits`, `metal`, `crystal`).`n- **Research Tier Cost**: The Research Cost Block values for one research tier.
- **Standardize Command**: The CLI command defined in Requirement 5.

## Requirements

### Requirement 1: Syntax highlighting and validation for `.window` and `.playerthemes`

**User Story:** As a mod developer, I want `.window` and `.playerthemes` files colored and validated, so that they are as readable and checked as other mod files.

#### Acceptance Criteria

1. THE Extension SHALL register each New File Type under the Language Identifier `soase` and color it with the existing Grammar, extended only where the surveyed shapes require it.
2. THE Engine SHALL validate each New File Type against a bundled Definition.
3. THE Definition for each New File Type SHALL be constructed from the Reference Root, and from Known-Good Mods where the Reference Root does not show a shape. THE `.window` Definitions SHALL be one closed key set per screen file, keyed by the file name: a key is valid only at its header path within that screen, a key that is missing from the file SHALL be reported as a warning, and a key that is unknown or at a different header path SHALL be reported as an error. A `.window` file whose name matches no screen Definition SHALL be reported as an error. THE `.playerthemes` Definition SHALL be a closed key set with the same missing and unknown key severities.
4. THE `PROVENANCE.json` entry for each Definition SHALL record the evidence used: file kind, keys, observed shapes and counts, and whether it came from the Reference Root or a Known-Good Mod.
5. THE feature SHALL NOT copy base game or mod files into the repository, tests, fixtures or docs.
6. IF the evidence for a key, shape or range is missing or contradictory, THEN THE feature SHALL stop and report instead of choosing a default.
7. THE CLI, THE MCP server and THE LSP server SHALL return identical Diagnostics for the same New File Type input.

### Requirement 2: `.manifest` highlighting, validation and reference popups

**User Story:** As a mod developer, I want `.manifest` files colored and validated, with a popup for each referenced file, so that I can see what a Manifest Entry points to and which Layer provides it.

#### Acceptance Criteria

1. THE Extension SHALL register `.manifest` under the Language Identifier `soase` and SHALL color Manifest Files.
2. THE Engine SHALL validate the content of a Manifest File in addition to the existing `manifest check` and `manifest sync` behavior, and SHALL NOT change the output of `manifest sync`. `manifest check` output changes only by no longer reporting an unresolved Manifest Entry when a declared Layer is missing or unusable (criterion 6).
3. THE Engine SHALL reuse the rules in `manifest_rules.json`.
4. WHEN a user hovers a Manifest Entry in VS Code, THE Server SHALL return a popup naming the referenced file and the Layer that provides it, in the same form as the popup for entity references. This applies to every manifest type that has a rule in `manifest_rules.json`.
5. IF no Layer provides the referenced file, THEN THE popup SHALL say so and THE Engine SHALL report the unresolved Manifest Entry as a Diagnostic.
6. IF a declared Layer is missing or unusable, THEN THE Engine SHALL report the existing limited-reference-check notice for a Manifest File in `validate_file` and SHALL NOT report an unresolved Manifest Entry in `validate_file` or `manifest check`.

### Requirement 3: Syntax highlighting only for `.mesh`

**User Story:** As a mod developer, I want `.mesh` files colored, so that their text content is readable.

#### Acceptance Criteria

1. THE Extension SHALL register `.mesh` under the Language Identifier `soase` and color text `.mesh` files with the existing Grammar, extended only where the surveyed shapes require it.
2. THE Engine, THE Server and THE CLI SHALL NOT validate `.mesh` files.
3. IF a `.mesh` file is binary, THEN THE Extension SHALL NOT color it and SHALL NOT report an error, and no Engine component SHALL validate it.

### Requirement 4: Clickable links in popups

**User Story:** As a mod developer, I want the file names in popups to be links, so that I can open the defining file directly.

#### Acceptance Criteria

1. WHERE a hover popup names an entity reference and the Layer that defines it, THE Server SHALL return the name as a link to the defining file.
2. WHERE a hover popup names a Manifest Entry and the Layer that provides the file, THE Server SHALL return the name as a link to that file.
3. THE link target SHALL come from the same resolution used by go-to-definition.
4. IF the target file cannot be resolved, THEN THE popup SHALL show the name as plain text.
5. THE popup text SHALL NOT expose a machine-specific absolute path other than inside the link target.

### Requirement 5: Research tier cost settings and Standardize Command

**User Story:** As a mod developer, I want research tier costs defined in `soase.json` with base game defaults, and a command that applies them to my project, so that costs are uniform across my research subjects.

#### Acceptance Criteria

1. THE feature SHALL derive the default Research Tier Cost values and the set of keys in the Research Cost Block from a survey of research subjects in the Rebellion 1.98 Reference Root, cross-checked against the research cost settings of the zombiesrus5 plugin (recorded in `reference/plugin-bytecode-findings.md`), and SHALL record the survey in `reference/`. The default values SHALL be the zombiesrus5 plugin defaults, which equal the most common base game value set per tier.
2. WHERE the base game has research subjects that deviate from the most common value set of their tier, THE Standardize Command SHALL treat them like any other subject and rewrite them to the configured values.
3. THE settings in `soase.json` SHALL let the user override the Research Tier Cost for each tier, and the settings precedence in `tech.md` SHALL apply.
4. THE CLI SHALL provide a Standardize Command that rewrites the Research Cost Block of research subjects in the project to match the effective settings. It SHALL follow the pattern of `manifest sync`: a dry run by default, `--write` to apply, and `<name>.old` backups.
5. THE Standardize Command SHALL change only the Project Layer and SHALL NOT write to a Reference Root or a parent Layer.
6. THE Standardize Command SHALL report which files and values it changed or would change.
7. IF a setting is invalid, THEN THE Standardize Command SHALL exit non-zero and write nothing.
8. THE MCP server SHALL expose the same operation as a tool that calls the same Engine function as the CLI and returns the same result, with the same dry-run default.
9. WHEN the new settings or command ship, THE package version and `SERVER_VERSION` SHALL be incremented as set out in `tech.md`, and the README and `soase.json` documentation SHALL be updated.
10. WHEN a research subject in the Project Layer has a Research Cost Block value that differs from the effective setting for its tier, THE Engine SHALL report one Diagnostic of severity information for that subject, in `validate_file` and `validate_directory`.
11. THE Diagnostic SHALL name the differing keys with their current and configured values, SHALL be anchored to the `Tier` line of the subject, and SHALL NOT be reported for a subject whose values all match.
12. THE Diagnostic SHALL use a new stable code in the validator family, listed in the Diagnostic catalogue and the README Diagnostic codes table, and SHALL be removable through the existing `disabledCodes` setting.
13. THE Diagnostic SHALL NOT be reported for files in a Reference Root or a parent Layer, for a subject whose tier has no configured value, or when a research setting is invalid. The Diagnostics for an invalid setting stay as they are.
14. THE Standardize Command and the Diagnostic SHALL use the same comparison, so that after the command writes, the Diagnostic is no longer reported for the written files.

### Requirement 6: Popups and links for every file reference

**User Story:** As a mod developer, I want every value that names a file to produce a popup and a link, so that I can see which Layer provides each file and open it.

#### Acceptance Criteria

1. WHEN a user hovers a value that names a file in any file type the Engine supports, including `.playerThemes` and `.window`, THE Server SHALL return a popup that names the file and the Layer that provides it, with the file name as a link, in the same form as the popup for entity references.
2. WHEN a user requests go-to-definition on such a value, THE Server SHALL return the file from the highest Layer that provides it.
3. THE set of keys that name files SHALL be derived from an audit of every bundled Definition against the Reference Root, and each such key SHALL be declared as a reference of the matching kind in its Definition. A key whose value names a file but whose kind is not one the Engine resolves SHALL be reported to the maintainer instead of being given a guessed kind.
4. THE feature SHALL resolve a name the same way the Engine resolves the same reference kind elsewhere, including any extension handling of that kind.
5. WHERE the survey shows that every value of a key in the Reference Root and the Known-Good Mods resolves, THE Engine SHALL report an unresolved value of that key like any other unresolved reference of that kind; otherwise THE feature SHALL stop and report for that key instead of enforcing the rule.
6. THE popup text SHALL NOT expose a machine-specific absolute path other than inside the link target.
7. THE Engine SHALL resolve font names (`Font/*.font`), pipeline effect names (`PipelineEffect/*.fx`) and texture animation names (`TextureAnimations/*.texanim`) as reference kinds, so that keys holding them produce popups and links like other file references.
8. THE Engine SHALL enforce the unresolved-reference report for every key whose surveyed values, in the Reference Root and in the Known-Good Mods, all resolve, regardless of how few distinct values the key has.
9. THE `sharedCapitalShip` keys of `.window` files SHALL resolve as entity names, and `homePlanetType` of `.galaxy` files SHALL resolve as a galaxy design name defined in the galaxy scenario definition.
10. THE feature SHALL NOT resolve brush animation names (`animation-<Name>` headers in `.brushanimations` files) in this specification.

## Implementation Order

1. Requirement 1 and Requirement 3 (file registration, Grammar extension, and for Requirement 1 the Definitions), since they extend existing mechanisms and Requirement 2 reuses the registration.
2. Requirement 2 (manifest validation and popups).
3. Requirement 4 (links), which builds on the popups from Requirement 2.
4. Requirement 5 (settings, Engine function, CLI command, MCP tool), which is independent and has a survey step first.

## Open Questions

0. Requirement 6, criterion 10: brush animation names (4 keys in two `.window` files, defined in one `.brushanimations` file) have no popup until a later specification adds a name source for header-suffix names.

1. Requirement 2: what is a Manifest Entry exactly, and does the existing manifest parser expose each entry's span for hover? To be resolved in the design.
2. Requirement 5: does the plugin's research cost settings match the Research Cost Block exactly? Resolved by the survey in acceptance criterion 1.
