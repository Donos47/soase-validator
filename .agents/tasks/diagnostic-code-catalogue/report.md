# Final report: diagnostic code catalogue

The work is done and committed. The catalogue now holds 27 two-digit codes. The code and severity revision shipped as **0.4.0**, not 0.3.5; item 6 explains why. I did not change any file or commit in this step.

## 1. Catalogue location and structure
- The catalogue lives in `src/soase_validator/engine/diagnostics.py` and nowhere else.
- Each code is one module-level frozen, slotted `CodeInfo` constant with `code`, `family` (derived from the code), `severity` and `title`. An example is `V02 = CodeInfo("SOASE-V02", Severity.ERROR, ...)`.
- `ALL_CODES` is an ordered tuple of those constants, and `CODE_CATALOGUE: dict[str, CodeInfo]` is built from it. It has 27 entries: P01–P05, V01–V10, R01, C01–C05, M01–M04, D01 and X01.
- `make_diagnostic(file, range, info, message, data=None, severity=None)` builds a `Diagnostic`. Emit sites use `X.code` and `X.severity`. A severity override has to be an explicit `severity=` argument, so every difference from the catalogue shows up in the code.
- `filter_disabled` is unchanged.
- `validator.py`, `screens.py` and `facade.py` no longer fall back to ERROR or WARNING for an unknown code.

## 2. Drift test
- The mechanism is `tests/test_code_catalogue.py`. It reads the non-Python files as text and compares them with `CODE_CATALOGUE`. Nothing is generated, so nothing new ships in the `.vsix`.
- It checks that the root README "Diagnostic codes" table matches the catalogue's code, severity and title (backticks stripped) in catalogue order.
- It checks that every `SOASE-` token in these files is a catalogue code, and that none has the old three-digit shape:
  - both READMEs, above the changelog;
  - `vscode-extension/package.json`;
  - `stub-constants.ts`;
  - `PROVENANCE.json`;
  - `.kiro/steering/*.md`.
- It checks that no `SOASE-` literal appears in `src/`, `tests/` or `tools/` outside `diagnostics.py` and the test itself.
- It runs catalogue self-checks: unique keys, family equals the code's letter, the pattern `^SOASE-[PVRCMDX]\d{2}$`, and `severity` is a `Severity`.
- FEAT-002 confirmed the test fails when a README row's severity or the stub code is altered, then restored both.
- It does not scan `.kiro/specs`.

## 3. Emit sites whose severity differs from the catalogue
- **Screens V04:** `screens.py` emits "Required key … is missing" in screen files as WARNING, while the catalogue says error. This is the only fixed difference, and the maintainer still has to confirm it. It is a warning in the golden baseline (3 `.window` findings).
- **M02:** it follows `manifest.unreferencedSeverity`, which accepts error, warning or info. The default is now `error`, so M02 does not differ from the catalogue by default. Only a user override makes it differ.
- The old P004 override is gone. It split into P02 (error) and P03 (warning), both at catalogue severity.
- No other emit site overrides the catalogue.

## 4. Decisions and how each was applied
- **Five parser codes:**
  - P01 error, "Missing or invalid file header (TXT or TXT2)".
  - P02 error, "SinsArchiveVersion value is not an integer".
  - P03 warning, "Unrecognised SinsArchiveVersion for the game version".
  - P04 error, "Line could not be parsed and was skipped".
  - P05 warning, "Unterminated quoted string".
  - Old to new: P001→P01, P002→P04, P003→P05, and P004→P02 (not an integer) or P03 (unrecognised).
  - A TXT2 file with no `SinsArchiveVersion` line stays V04.
  - The README table has these five rows, and the `parser.py` emit sites were edited by hand.
- **Other renumbering:** V010–V100→V01–V10, R010→R01, C010–C050→C01–C05, M010–M040→M01–M04, D001→D01, X001→X01.
- **Severity changes:** P03 info→warning, P05 error→warning, and V09, R01, C01 and M01 error→warning. M02 went from info to error. R01, V09, C01 and M01 are warnings, M04 is info and X01 is error, as the maintainer confirmed.
- **M02 default error:** the default of `manifest.unreferencedSeverity` changed from info to error in `config.py` and in the README settings row. `package.json` documents no default, so it did not change. The setting stays configurable.
- **Golden baseline:** `tests/test_golden.py` now counts error and warning findings. The baseline in `tests/golden_baseline.json` was regenerated against the Reference Root, read in place. It has 12 rows, and the `errors` key became `findings` with a severity on each row. The baseline is not clean, as these rows show:

| Code | Severity | File kind | Key or shape | Findings |
| --- | --- | --- | --- | --- |
| P04 | error | `.str` | skipped line | 5 |
| P04 | error | `.window` | skipped line | 3 |
| R01 | warning | `.brushes` | Texture | 1 (new) |
| R01 | warning | `.entity` | Brush | 4 |
| R01 | warning | `.entity` | Entity | 20 |
| R01 | warning | `.entity` | Particle | 1 |
| R01 | warning | `.entity` | StringInfo | 37 |
| R01 | warning | `.galaxy` | GalaxyDesign | 58 |
| R01 | warning | `.particle` | Mesh | 1 |
| R01 | warning | `.particle` | Texture | 2 |
| V01 | error | `.entity` | Weapon | 1 |
| V04 | warning | `.window` | required key missing | 3 (new) |

  - The V04 row uses a fixed shape label added to `_shape`.
  - Info findings (V08 132, V10 107, M04 1) are not counted.
  - The `.brushes` Texture row was added by `abc5b0c`, then dropped in `7db3ef8` ("Drop the .brushes Texture entry from the baseline"). The 12-row count comes from FEAT-001's findings, so the current file has one fewer row.
- **No aliases, breaking-change note:** the old codes simply stop working. Both READMEs mark this as breaking, with the old-to-new mapping covering all 26 old codes. The note sits in the `0.4.0` Changed section, not 0.3.5.
- **C01 message:** it is now exactly `Layer cycle: <paths joined by ' -> '>. Each Layer's soase.json "extends" points back to a Layer already in the chain. The repeat is ignored. Remove one "extends" entry to break the loop.` The C01 title is "Circular layer dependency". `tests/test_chain.py` asserts the message, and the last commit aligned the changelog bullet with it.
- **Still open:** CLI and `tools/audit.py` exit status count errors only. Runs with only R01, V09, C01, M01, P03 or P05 findings now exit 0. This is unchanged. The maintainer's later decision keeps it errors-only until a `--fail-on` option handles warnings. Three CLI tests changed to expect exit 0:
  - `test_check_reports_an_unlisted_file_as_a_warning`, renamed;
  - two unresolved-reference tests in `tests/test_cli_validate.py`.

## 5. User-facing breakage
- **`disabledCodes` and old codes:**
  - `_parse_codes` accepts any non-empty string and upper-cases it. It does not check against the catalogue.
  - Old codes load silently, match nothing, and hide nothing. Diagnostics users had hidden reappear.
  - There is no validation, warning or alias.
- **Places that accept codes:**
  - `soase.json`, including the nearest project file;
  - the environment;
  - the editor setting `soase-validator.disabledCodes`, a `string[]` with no enum;
  - the MCP `configure` tool.
  - `manifest.exemptUnlisted` and `exemptUnreferenced` hold patterns, not codes.
- **M02 default:** `manifest.unreferencedSeverity` now defaults to `error` instead of `info`. Unreferenced manifest entries are errors unless the user sets another value.
- **Wire output:** LSP `code`, MCP `code`, CLI text and the VS Code UI emit two-digit codes, for example `SOASE-V02`.
- **Other visible changes:** the six severity changes in section 4, the new C01 message, and the new V04 warning rows in the baseline.

## 6. Version
`tech.md` would call a Diagnostic code change a minor bump, and `plan.md` first said the version stays 0.3.5. The `verdict.json` review asked for a revert to 0.3.5, but the maintainer's later convergence correction overrides it. 0.3.5 ships only the file icon, and the revision is a breaking release as **0.4.0**.

The current tree matches that:
- `pyproject.toml`, `SERVER_VERSION` in `lsp/server.py` and `vscode-extension/package.json` all read 0.4.0.
- Commit `95bd75e` made the bump, and a 0.4.0 `.vsix` was built.
- Both READMEs have an undated `### 0.4.0` entry above 0.3.5.

So the version did not stay 0.3.5. I did not check `uv.lock` or `package-lock.json` in this step. The `.kiro/specs` text is left as historical, per the maintainer.

## 7. Commits (`6459041..HEAD`)
```
7eb4630 (HEAD -> main) docs: Align the C01 changelog bullet with its message
7db3ef8 test(golden): Drop the .brushes Texture entry from the baseline
0fd5147 docs: Note exit status in the 0.4.0 changelog
95bd75e chore: Release the code revision as 0.4.0
6a430a8 test: Check the code catalogue against README and extension
993369f feat(vscode): Use revised Diagnostic codes in settings text and stub
2348976 docs: Apply the revised Diagnostic code table to docs
abc5b0c test(golden): Update baseline for renumbered codes and severities
72af2ef feat(engine): Renumber Diagnostic codes and centralise the catalogue
```
The only untracked item is `.agents/`.

## 8. Not run and old-code search
- **Search:**
  - I searched the repo for old three-digit codes with `git grep`, excluding `.kiro/specs`, `uv.lock` and `package-lock.json`.
  - The hits are the old-to-new mapping bullets in `README.md:538` and `vscode-extension/README.md:340`.
  - The other `README.md` and `vscode-extension/README.md` hits are older changelog entries.
  - The remaining hits are `D103` in `pyproject.toml` (a ruff rule) and one false positive in the binary `icon.png`.
  - No old code remains in source, tests, tools, steering, `PROVENANCE.json` or `package.json`.
  - `.kiro/specs` still contains old codes, as the maintainer intended. `design.md` also still says `SOASE-C001` for an invalid `soase.json`. That legacy code is not in the catalogue.
- **Not run in this step:** I ran no tests, lint or build. These results come from the FEAT findings:
  - `ruff check` and `ruff format --check` passed.
  - `pytest` gave 1404 passed, 6 skipped and 4 failed. The six skips are unaudited game versions with no Reference Root.
  - The 4 failures are `test_p09_enum_membership.py` ×2 and `test_p11_structural_diagnostics.py` ×2. They fail identically on `6459041`, and the maintainer says they are fixed on a separate branch.
  - The golden test passed with `SOASE_REFERENCE_ROOT_REBELLION_198` set.
  - The extension `compile`, `lint`, `test` and `package` runs passed.
  - `pip-audit` was not mentioned in the findings.
  - The commits after FEAT-002 (`95bd75e`, `0fd5147`, `7db3ef8`, `7eb4630`) have no recorded rerun here.
