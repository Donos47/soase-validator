# Report: MCP and CLI consolidation for 0.4.0

## (a) Drafted explanations, causes and fixes (for maintainer review)

Source of truth: `CODE_CATALOGUE` in `src/soase_validator/engine/diagnostics.py`. The text was drafted from the emit sites, `design.md`, `requirements.md` and the README. `-` means the catalogue holds no value.

Severity descriptions (`SEVERITY_DESCRIPTIONS`, quoted verbatim in the README):

- error: The game will crash when loading the file.
- warning: Significant, but the game will not crash.
- info: Formatting, design deviations and style.

### Parser

**SOASE-P01** (error) Missing or invalid file header (TXT or TXT2)
- Explanation: The file does not start with a TXT or TXT2 header line, so it is not read as a text mod file.
- Cause: The first non-blank line is neither TXT nor TXT2.
- Fix: Make the first non-blank line TXT or TXT2.

**SOASE-P02** (error) SinsArchiveVersion value is not an integer
- Explanation: The SinsArchiveVersion line does not hold a whole number.
- Cause: -
- Fix: Write an integer after SinsArchiveVersion.

**SOASE-P03** (warning) Unrecognised SinsArchiveVersion for the game version
- Explanation: The SinsArchiveVersion is not a known version, or is newer than the project's game version. The file is validated at the project's game version.
- Cause: The number is not a known SinsArchiveVersion, or it belongs to a game version newer than the project's.
- Fix: -

**SOASE-P04** (error) Line could not be parsed and was skipped
- Explanation: A line could not be read and was skipped. The rest of the file is still checked.
- Cause: A value must be a quoted string, TRUE or FALSE, a number, a hexadecimal token or a bracket list. A line with another value, an equals sign outside the form key = "value", or text after a closing quote cannot be parsed.
- Fix: Rewrite the line with one of those value shapes and nothing after a closing quote.

**SOASE-P05** (warning) Unterminated quoted string
- Explanation: A quoted string has no closing quote.
- Cause: The value opens a quote that is not closed on the same line.
- Fix: Add the closing quote.

### Validator

**SOASE-V01** (error) Unknown entityType for the game version
- Explanation: The entityType value is not an entity type defined for the project's game version, so the file is not checked against an entity structure.
- Cause: -
- Fix: -

**SOASE-V02** (error) Unknown key for the structure
- Explanation: A key is not defined by the structure it appears in, or by the branch selected there. The message names the branch, or the SinsArchiveVersion, that defines it when it exists elsewhere.
- Cause: The key is not part of the governing structure or selected branch, or it exists only in another branch or in a newer SinsArchiveVersion.
- Fix: -

**SOASE-V03** (error) Iterative count mismatch or limit exceeded
- Explanation: The count line of a counted list differs from the number of entries after it, exceeds the limit, or an entry has no count line before it.
- Cause: -
- Fix: Make the count equal to the number of entries, within the limit.

**SOASE-V04** (error) Required field missing
- Explanation: A key that the structure requires is missing. The finding names the key and the block. A file with no entityType, or a TXT2 file with no SinsArchiveVersion, is reported on its header line.
- Cause: -
- Fix: Add the missing key.

**SOASE-V05** (error) Invalid value for the field
- Explanation: A value does not fit its field: a primitive check failed, the value is not a member of the enumeration for the game version, or a block was found where a value belongs or the reverse.
- Cause: -
- Fix: -

**SOASE-V06** (error) Key out of the declared order
- Explanation: A key appears out of the order its structure declares. Only keys outside the longest in-order run are reported.
- Cause: -
- Fix: Move the key to the position the message names.

**SOASE-V07** (error) Duplicate key in a block
- Explanation: A key or count line is used more often in a block than its structure allows. The message gives the line of the first use.
- Cause: -
- Fix: Remove the repeated key.

**SOASE-V08** (info) Unexpected indentation
- Explanation: A line is not at the indentation its block expects.
- Cause: -
- Fix: Indent the line like the line or block the message names.

**SOASE-V09** (warning) No screen Definition for the file name
- Explanation: A .window file is validated per screen, and no screen Definition matches its name.
- Cause: The file name is not the name of a screen.
- Fix: Name the file after the screen it defines.

**SOASE-V10** (info) Research costs differ from the configured tier costs
- Explanation: A research subject in the Project Layer has costs that differ from the configured costs of its tier.
- Cause: The configured research costs for the tier differ from the file.
- Fix: Run research standardize to apply the configured costs, or add this code to disabledCodes.

### Reference

**SOASE-R01** (warning) Unresolved reference
- Explanation: A name refers to an entry that no Layer of the Chain provides.
- Cause: The name is not provided by any configured Layer. A name from the base game is unresolved until a Reference Root provides it.
- Fix: Correct the name, or configure the Layer or Reference Root that provides it.

### Chain and configuration

**SOASE-C01** (warning) Circular layer dependency
- Explanation: The extends entries of the Layers' soase.json files lead back to a Layer already in the Chain. The repeat is ignored.
- Cause: A Layer's extends entry points back to a Layer already in the Chain.
- Fix: Remove one extends entry to break the loop.

**SOASE-C02** (warning) Layer missing or unusable
- Explanation: A configured Layer, Reference Root or Layer alias cannot be used.
- Cause: The path does not exist or does not look like a game data directory, an alias is not defined in the user file, or a soase.json cannot be read or holds an extends value that is not a list of non-empty strings.
- Fix: Correct the path, alias or extends value in the configuration.

**SOASE-C03** (info) Reference checks limited by missing Layers
- Explanation: A declared Layer is missing or unusable, so unresolved references are not reported for the file. The message names each such Layer.
- Cause: A declared Layer is missing or unusable.
- Fix: Make the named Layers available, or set suppressLimitedReferenceNotice to hide the notice.

**SOASE-C04** (info) Project file overrides a file of a lower Layer
- Explanation: A Project file has the same relative path as a file in a lower Layer, so it overrides that file. The message names the Layer. It is reported only when reportOverrides is set.
- Cause: -
- Fix: -

**SOASE-C05** (warning) File is outside every Mod Root; it was not validated
- Explanation: The file, or every supported file of a directory, lies outside every Mod Root and was not validated.
- Cause: -
- Fix: Add a manifest (for example entity.manifest) to the mod folder, or set modRoots in soase.json.

### Manifest

**SOASE-M01** (warning) File not listed in governing manifest
- Explanation: The governing manifest does not list the file. The game will not load the file and may fail to start.
- Cause: -
- Fix: Add the entry to the manifest.

**SOASE-M02** (error) Manifest entry matches no file in any Layer
- Explanation: A manifest entry names a file that no Layer holds. The severity is set by manifest.unreferencedSeverity.
- Cause: -
- Fix: -

**SOASE-M03** (error) Manifest count differs from the listed names
- Explanation: The count line of a manifest differs from the number of names it lists.
- Cause: -
- Fix: Set the count to the number of listed names.

**SOASE-M04** (info) Duplicate manifest entry
- Explanation: A name is listed more than once in a manifest. The message gives the line of the first entry.
- Cause: -
- Fix: Remove the duplicate entry.

### Definition load and internal

**SOASE-D01** (warning) Definition load problem
- Explanation: A Definition has a problem found when it was loaded, such as a reference to an unknown structure, a screen defined twice or a malformed constraint attribute. Loading continues.
- Cause: -
- Fix: -

**SOASE-X01** (error) Internal error; results may be partial
- Explanation: An unexpected internal error occurred, so the results for the file may be partial. Details are written to the log.
- Cause: -
- Fix: -

## (b) Codes whose cause or fix the repo could not establish

Cause left empty (16): SOASE-P02, V01, V03, V04, V05, V06, V07, V08, C04, C05, M01, M02, M03, M04, D01, X01. For these the explanation already states the condition, and no further source in the repo names a distinct cause.

Fix left empty (8): SOASE-P03, V01, V02, V05, C04, M02, D01, X01. The fix depends on intent (which key, value or version is meant) or on the message detail, so the repo does not establish a general fix.

Maintainer review is most useful for V01, V05 and M02, where a cause and fix would help agents most.

## (c) Error-reporting approach

Every MCP tool signals failure by raising. Bad input raises `ValueError`, which the SDK returns as an error result. `research_standardize` no longer returns an `error` or `config_problems` field. It raises a `ValueError` whose message lists each `setting: message`. Plan problems (the `problems` field, files left unplanned) stay a normal result field, because the call itself succeeded.

## (d) How the report-writing validate is annotated, and why

`validate` is annotated `read_only_hint=False`, `destructive_hint=False`, `idempotent_hint=True`, `open_world_hint=False`.

- Not read-only: with `output_path` it writes a report file, and a tool that can write must not claim read-only.
- `destructive_hint=False`: the only write is the file the caller names, and the call never changes mod files, configuration or anything else.
- Idempotent: the same input gives the same report file.
- Open point: overwriting an existing report is a destructive edge. The tool description says so. The review (low finding) suggests `destructive_hint=True`; the maintainer may prefer that.

Other annotations: `diagnostic_codes`, `describe` and `get_config` are read-only, idempotent and closed-world. `configure`, `manifest_sync` and `research_standardize` are non-read-only, destructive, idempotent. `edit_layers` is non-read-only, destructive, not idempotent. `manifest_sync` and `research_standardize` write `.old` backups.

## (e) Decisions the brief left open, the stale-index caveat, steering edits, decision 8

Decisions taken in `plan.md`:

1. `validate` result shape: `{"files": {path: [diagnostic, ...]}, "summary": {error, warning, info}, "codes": {...}}`. A file path gives a one-entry `files` map; the old `diagnostics` key is gone. With `output_path` the result is the report summary (`report`, `files_validated`, `files_with_findings`, `by_code`, `top_files`) plus `summary` and `codes`; `counts` becomes `summary`. The report file layout is unchanged.
2. A directory path goes to `validate_directory`, any other path to `validate_file`; a missing path keeps the old behaviour. `text` with a directory raises `ValueError`.
3. `min_severity` (`error`, `warning`, `info`) keeps findings at or above it. It applies before counts, the report file and the CLI exit status, so `--fail-on` below `--min-severity` never triggers. `files_validated` comes from unfiltered results because it keys on SOASE-C05.
4. `codes` legend entry: `{severity, title, explanation, cause, fix}`, `cause` and `fix` omitted when empty, only for codes present in the result.
5. `diagnostic_codes(codes?)` returns unknown requested codes in an `unknown` list instead of raising. Matching is case-insensitive. The CLI `codes` prints unknown codes on stderr and exits 0.
6. `describe`: `field` without `structure` raises `ValueError`. Structure plus field returns `{found, help}`. Structure only returns `{structure, definition}` and raises for an unknown structure. No mode returns the entity-type listing.
7. Error reporting: see (c).
8. `configure(user=...)` applies to `reference_root` only. With `user` the root is written unconditionally to `defaultReferenceRoots` in the user file, and the project `soase.json` is touched only if another project value is supplied. Without `user`, existing `configure_project` rules apply. `user` without `reference_root` has no effect.
9. Annotations: see (d).
10. `__version__` is derived from `importlib.metadata.version("soase-validator")` (fallback `0+unknown`). The LSP, MCP and CLI report it, no literal version remains in `src`, and no version number changed. Tests assert it equals the `pyproject.toml` version. The 0.4.0 changelog lists the fix under Fixed.
11. Steering docs updated for removed names (below).

Steering-doc edits (`.kiro/specs/` untouched):
- `product.md`: manifest line now reads "`validate` reports manifest Diagnostics, `manifest sync`"; the MCP sentence lists `configure`, `get_config`, `edit_layers`, Game Version listing in `get_config`, `diagnostic_codes` and `describe`, and drops `set_reference_root` and `versions`.
- `structure.md`: `cli/main.py` comment now reads "init, config, validate, manifest, research, codes".
- `tech.md`: the versioning rule no longer says `SERVER_VERSION` in `lsp/server.py` carries the version; it says `__version__` reads the installed distribution version, so a bump touches `pyproject.toml` only.

Stale-index caveat: `validate` on a single file does not re-read the Project's own Layers from disk, while `validate` on a directory does (`refresh=True` on the first file of a Project). In a long-running MCP server, a manifest check through a single-file `validate` can use a Layer index older than the disk. The removed `manifest_check` refreshed. This matches the LSP and the old `validate_file`. Facade behaviour is unchanged and the tool description states it. `Engine.manifest_check` stays in the facade, unused by front ends and still covered by `tests/test_engine_facade.py`.

Verified decision 8 finding (manifest question), checked by reading `Engine.validate_file`, `_validate_into`, `_walk_into` and `manifest_check` and by a throwaway probe against a temp project (wrong count, duplicate entry, entry matching no file, one unlisted `.entity`):
- `validate_file(<project>/entity.manifest)` returns M03, M04 and M02 on the manifest, with the same lines as `manifest_check`.
- `validate_file(<project>/GameInfo/b.entity)` (unlisted) returns M01 on the entity file.
- `validate_directory(<project>)` returns M02 to M04 under the manifest and M01 under the unlisted file, the same set as `manifest_check`.
- So `manifest_check` was dropped with no workaround.

## Extension results (`vscode-extension/`, Node 24)

| Command | Result |
| --- | --- |
| `npm run compile` | exit 0 |
| `npm run lint` | exit 0 |
| `npm run test` | exit 0, 15 passing; the host run reports no host test files and is skipped |
| `npm run package` | exit 0, 386 files |

Package: `vscode-extension/dist/soase-validator-0.4.0.vsix` (772658 bytes). `dist/soase-validator-0.3.5.vsix` is untouched. The `dist` folder is git-ignored.

## Commits made

| Sha | Message |
| --- | --- |
| c0a9828 | docs(agents): Add the MCP and CLI consolidation plan |
| a223f32 | feat(engine): Add code explanations and shared report helpers |
| b941ce2 | feat(mcp)!: Consolidate the MCP tools |
| a3f5c83 | feat(cli)!: Consolidate the CLI commands |
| 27f4fb1 | docs: Describe the consolidated MCP tools and CLI |
| (this commit) | docs(agents): Add the review verdict and report |

The final commit's sha is not known when this file is written. `git -P log -n 1` shows it.
