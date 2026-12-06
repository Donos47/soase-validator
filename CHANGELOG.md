# Changelog

Newest first. Releases without a date are not yet published.

## 0.4.0 - 2026-12-06

### Added

- `validate --fail-on error|warning|info` sets the lowest severity that makes the exit status 1. The default is `error`.
- `validate --min-severity error|warning|info` keeps only Diagnostics at or above that severity in the output, the counts, the report and the exit status.
- `soase-validator codes [CODE...]` and the MCP `diagnostic_codes` tool explain Diagnostic codes: severity, title, explanation and, where the repository establishes them, cause and fix. The MCP `soase://diagnostic-codes` resource serves the same catalogue, and every MCP `validate` result carries the explanation of the codes it contains.
- The MCP `describe` tool looks up a field, a structure or the `entityType` values of a Game Version.
- The MCP server sends instructions that define Layer, Chain, Reference Root and Mod Root, state what each severity means and give the order in which to use the tools. Every tool carries annotations that mark it as read-only or not, destructive or not, idempotent or not.
- `soase-validator init --user` and the MCP `configure` tool with `user` store the Reference Root as the user-level default.
- `soase-validator config show` and the MCP `get_config` tool list the Game Versions with their audit status and the unverified version gate tokens.

### Changed

- **Breaking:** Diagnostic codes are renumbered to a letter and two digits (for example `SOASE-V02`). The old three-digit codes stop working and have no aliases. A code in `disabledCodes` that uses the old form no longer matches anything, so Diagnostics that it hid are reported again. Update `disabledCodes` in `soase.json`, environment settings and editor settings.
- There are five parser codes: `SOASE-P01` (header), `SOASE-P02` (`SinsArchiveVersion` is not an integer), `SOASE-P03` (unrecognised `SinsArchiveVersion`), `SOASE-P04` (line skipped) and `SOASE-P05` (unterminated quoted string).
- Seven severities change: `SOASE-P03`, `SOASE-P05`, `SOASE-V09`, `SOASE-R01`, `SOASE-C01` and `SOASE-M01` are warnings, and `SOASE-M02` is an error.
- `manifest.unreferencedSeverity` now defaults to `error`.
- The CLI and audit exit status still depend on errors only by default. A Diagnostic that is now a warning no longer counts toward exit status 1, and `SOASE-M02` now does. Use `validate --fail-on warning` to fail on warnings as well.
- `SOASE-C01` is titled "Circular layer dependency", and its message now names the Layers in the loop, explains that each Layer's `extends` points back to a Layer already in the chain and tells you to remove one `extends` entry.
- **Breaking:** The MCP server has eight tools: `validate`, `diagnostic_codes`, `describe`, `get_config`, `configure`, `edit_layers`, `manifest_sync` and `research_standardize`. The tools and commands listed under Removed are gone. Update any MCP auto-approve or allow list that names an old tool, because an entry for a removed tool no longer matches anything and the new tools need their own entries.
- **Breaking:** The MCP `validate` result is `{"files": {path: [diagnostic, ...]}, "summary": {"error": n, "warning": n, "info": n}, "codes": {...}}`. A file path gives a one-entry `files` map, and the `diagnostics` key of `validate_file` is gone. With `output_path` the result keeps `report`, `files_validated`, `files_with_findings`, `by_code` and `top_files`, adds `summary` and `codes`, and `counts` becomes `summary`. The report file layout is unchanged.
- **Breaking:** Every MCP tool signals failure by raising an error with a message. `research_standardize` no longer returns `error` or `config_problems` for invalid research settings; the error message lists each `setting: message`. Plan problems stay in the `problems` field of a normal result.
- The "No Reference Root configured" hint names `soase-validator init --reference-root <path> [--game-version <version>] [--user]`.
- The test suite is consolidated: tests that repeated each other across the Engine, CLI, MCP server and language server are merged, and compound tests are split so that each asserts one behaviour. Shared builders live in `tests/engine_helpers.py` and `tests/definition_helpers.py`. Coverage is unchanged and shipped behaviour is not affected.

Old codes map to new codes as follows, without the `SOASE-` prefix:

| Old | New |
| --- | --- |
| `P001` | `P01` |
| `P002` | `P04` |
| `P003` | `P05` |
| `P004` | `P02` (not an integer) or `P03` (unrecognised) |
| `V010` | `V01` |
| `V020` | `V02` |
| `V030` | `V03` |
| `V040` | `V04` |
| `V050` | `V05` |
| `V060` | `V06` |
| `V070` | `V07` |
| `V080` | `V08` |
| `V090` | `V09` |
| `V100` | `V10` |
| `R010` | `R01` |
| `C010` | `C01` |
| `C020` | `C02` |
| `C030` | `C03` |
| `C040` | `C04` |
| `C050` | `C05` |
| `M010` | `M01` |
| `M020` | `M02` |
| `M030` | `M03` |
| `M040` | `M04` |
| `D001` | `D01` |
| `X001` | `X01` |

### Removed

MCP tools:

| Removed tool | Replacement |
| --- | --- |
| `validate_file` | `validate` with a file path (and `text` for unsaved content) |
| `validate_directory` | `validate` with a directory path |
| `manifest_check` | `validate` with a project directory, or with a `.manifest` file |
| `field_help` | `describe` with `structure` and `field` |
| `list_entity_types` | `describe` with neither `structure` nor `field` |
| `set_reference_root` | `configure` with `reference_root`, and `user` for the user-level default |
| `versions` | `get_config`, which lists `game_versions` and `unverified_tokens` |
| `complete` | None. Completion stays available in the language server. |

CLI commands:

| Removed command | Replacement |
| --- | --- |
| `soase-validator config set-reference-root ROOT` | `soase-validator init --reference-root ROOT`, with `--user` for the user-level default |
| `soase-validator manifest check` | `soase-validator validate` on the project directory or a `.manifest` file |
| `soase-validator versions` | `soase-validator config show` |

Update MCP auto-approve lists that name any removed tool.

### Fixed

- `soase-validator --version` and the MCP server report the installed package version. The language server, the MCP server and the CLI read it from one source.

## 0.3.5 - 2026-12-06

### Added

- Show a SoaSE file icon for every supported file type in the VS Code file explorer and editor tabs. File icon themes that define their own icon for an extension keep theirs.

## 0.3.4 - 2026-12-04

### Fixed

- Validate `SteamMainMenuScreen.window` instead of reporting `SOASE-V090`. It uses the `MainMenuScreen` keys plus an optional `hasUpdateButton`; the privacy policy, GDPR and text entry keys are optional in it.
- Accept the `EnergyDamageAsDamageTarget` `buffEntityModifierType` and the `Smuggler` `linkedPlanetUpgradeType`.
- Resolve `.mp3` and `.wav` sound files, as well as `.ogg`, for sound file names.

## 0.3.3 - 2026-12-04

### Added

- Report a `TXT2` file that has no `SinsArchiveVersion` line as `SOASE-V040` on its header line. `TXT` files are not reported.

### Fixed

- Accept the `RestoreAntiMatterPerc` instant action, which takes `instantActionTriggerType`, `delayTime` and `antiMatterPerc` like `RestoreHullPointsPerc`.
- Name every selector value that defines an unknown key in the `SOASE-V020` hint, instead of only the first one, and say when the selector value used selects no branch.

## 0.3.2 - 2026-12-04

### Fixed

- Accept a key that several selected branches declare once per declaration. The second `buffType` of an Ability, in the `aiUseTime` branch, in the `aiUseTargetCondition` `HasBuff` branch or in both, no longer gives `SOASE-V070`, and a `DoDamage` with the `OnDamageTaken` trigger no longer gives `SOASE-V060` for its own `damageType`.
- Accept the player names of the Chain's `GalaxyScenarioDef` as the `owner` of a planet in a `.galaxy` file. A name that no player block and no `GalaxyScenarioDef` declares is now reported as `SOASE-R010` instead of `SOASE-V050`.
- Ignore files in the binary format: a file whose first line is `BIN` or `BIN2` is not parsed and gives no Diagnostics.
- Validate files with a `TXT` header, other than `.galaxy`, with the Rebellion 185 rules when the project is newer. Fields added in Rebellion 193, such as the minor faction fields of `SpawnShipsAtPlanet`, are no longer reported as missing in them.

### Changed

- `damageType` directly after the `OnDamageTaken` trigger is accepted for `ConvertDamageToAntiMatter` only.

## 0.3.1 - 2026-12-04

### Added

- Report a research subject in the Project Layer whose costs differ from the settings for its tier as the information Diagnostic `SOASE-V100`.
- Report unresolved names (`SOASE-R010`) for values that name a file in `.playerThemes`, `.window`, `.galaxy`, `.galaxyScenarioDef`, `.constants`, `.starscapedata`, `.particle` and `.sounddata` files. The keys `browseName`, `browseDescription`, `browsePictureName`, `textureAnimationName` and `alternateGroup` give popups and links only.
- Resolve the names of fonts (`Font/*.font`), pipeline effects (`PipelineEffect/*.fx`) and texture animations (`TextureAnimations/*.texanim`) as references.
- Hover and completion inside block Definitions (`.window` screens and `.playerThemes`), and hover for particle emitter contents.

### Fixed

- Hover popups with a link and go-to-definition for `.playerThemes` texture names.
- Hover popups with a link and go-to-definition for `.window` brush, string id, font and entity names.
- Hover popups with a link and go-to-definition for the file-naming values of `.galaxy`, `.galaxyScenarioDef`, `.constants`, `.starscapedata`, `.particle` and `.sounddata` files.

## 0.3.0 - 2026-12-04

### Added

- Validate `.window` files with a Definition for each screen file. A `.window` file with no matching screen Definition is reported as `SOASE-V090`.
- Validate `.playerThemes` files against a closed set of keys.
- Syntax coloring in VS Code for `.window`, `.playerThemes`, `.manifest` and text `.mesh` files.
- Hover popups on every manifest type that name the Layer providing the entry.
- Clickable file names in reference and manifest popups that open the file in the providing Layer.
- `research.tiers` settings for the Research Cost Block of each research tier.
- The `research standardize` command and the `research_standardize` MCP tool, which set research costs in the Project Layer (dry run by default).

### Changed

- `.mesh` files are never validated.

### Fixed

- `SOASE-M020` is no longer reported for manifest entries when the Chain is incomplete.
- `SOASE-C030` is reported on manifest files when the Chain is incomplete.

### Security

- Updated development dependencies of the VS Code extension to resolve the critical `cross-spawn` advisory.

## 0.2.1 - 2026-11-10

### Added

- `versions` lists the Game Version gate tokens that the Rebellion 1.98 data cannot verify, with the readings documented in `docs/version-gates.md`.

### Changed

- The packaged VS Code README names ZombiesRus5 and records the permission for the credited works.

### Fixed

- `SOASE-M010` is no longer reported for base game entity and galaxy files that the base game manifests leave unlisted.

## 0.2.0 - 2026-11-08

### Added

- Syntax coloring in VS Code for supported SoaSE files, using a TextMate grammar that works without the language server.

### Fixed

- A Texture name written as `.dds` or `.tga` resolves to the file with the other extension in `Textures`.
- Removed an invalid member from the Galaxy `recommendedGameType` values.

## 0.1.1 - 2026-11-10

### Added

- A `NOTICE` file crediting ZombiesRus5, GoaFan77, Stardock Entertainment and Ironclad Games.
- The VS Code extension icon.

### Changed

- `LICENSE` states the scope of the MIT License.

## 0.1.0 - 2026-11-08

Beta release candidate.

### Added

- The Engine, the `soase-validator` command-line tool, the `soase-validator-lsp` language server and the `soase-validator-mcp` MCP server.
- Validation of text mod files against bundled Definitions, reference resolution across a Chain of Layers, manifest check and sync, and completion, hover and go-to-definition.
- A VS Code extension that starts the language server through `uvx`, exposes the `soase.json` settings in the editor, and works in VS Code 1.131 or later and in Kiro.
