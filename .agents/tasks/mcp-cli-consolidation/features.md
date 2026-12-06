# Features: MCP and CLI consolidation for 0.4.0

Order is strict: FEAT-001, FEAT-002, FEAT-003, FEAT-004. FEAT-002 and FEAT-003 both need FEAT-001; FEAT-003 runs after FEAT-002 because the CLI tests compare against the new MCP `validate` result. Decisions that the brief left open are in `plan.md`.

## FEAT-001: Engine catalogue and shared helpers

Deliverables
- `CodeInfo` carries `explanation`, `cause` and `fix`; `SEVERITY_DESCRIPTIONS` states the severity philosophy.
- Facade methods `diagnostic_codes` and `code_legend`; `configure_project(user=...)`.
- `reports.py` min-severity filtering, legend and code-info conversion.
- `soase_validator.__version__` follows the installed package version.

Acceptance checks
- Every one of the 27 catalogue codes has a non-empty explanation. `cause` and `fix` are `None` or non-blank, and are `None` wherever the repo does not establish them.
- `tests/test_code_catalogue.py` fails when an explanation is missing or a severity has no description.
- `Engine.diagnostic_codes(["soase-v02", "SOASE-ZZ9"])` returns the V02 entry and lists `SOASE-ZZ9` as unknown.
- `build_report(results, min_severity=...)` drops findings below the level and keeps `files_validated` equal to the unfiltered value.
- `configure_project(user=True, reference_root=...)` writes `defaultReferenceRoots` in the user file, creates no project file when no other value is supplied, and reports the user file.
- `soase_validator.__version__` equals the `pyproject.toml` version.
- `uv run ruff check`, `ruff format --check` and the listed pytest files pass.

## FEAT-002: MCP server

Deliverables
- Exactly eight tools: `validate`, `diagnostic_codes`, `describe`, `get_config`, `configure`, `edit_layers`, `manifest_sync`, `research_standardize`; resources `soase://definitions/{structure}` and `soase://diagnostic-codes`.
- `validate` (path file or directory, `text` for files only, `output_path`, `min_severity`) with `summary` and `codes` in every result.
- `describe` in three modes; `get_config` includes game versions and unverified tokens; `configure` takes `user`.
- Server instructions, tool annotations, `serverInfo.version` equal to the package version.
- Failures are raised, including `research_standardize` with invalid settings.

Acceptance checks
- An in-memory SDK client lists exactly the eight tools and the two resource entries.
- `initialize` carries instructions that name Layer, Chain, Reference Root, Mod Root, the three severity descriptions and the order get_config, validate, describe and diagnostic_codes.
- Annotations match plan decision 9 (asserted per tool).
- `validate` on a project directory reports M01 to M04; on a single `.manifest` file it reports that manifest's M02 to M04; on the unlisted mod file it reports M01. Descriptions say so.
- `validate` with `text` and a directory path is an error. With `min_severity="error"` no warning or info remains and `summary` and `codes` match the filtered result. `codes` holds only codes present.
- `describe()` returns entity types, `describe(structure)` the Definition, `describe(structure, field)` the help, `describe(field=...)` is an error.
- `get_config` has no separate `versions` tool; `versions` and `set_reference_root` are not listed.
- `serverInfo.version` equals `pyproject.toml` version; stdout stays clean (`test_tools_leave_stdout_clean`).
- Parity tests (`tests/test_front_end_parity.py`) pass: CLI JSON diagnostics equal the MCP `files` entry.

## FEAT-003: CLI

Deliverables
- `validate --min-severity`, `--fail-on` kept.
- `init --user`, prompting kept; `config set-reference-root` removed.
- `config show` prints the Game Versions and unverified gate tokens; `versions` removed.
- `manifest check` removed, `manifest sync` kept; `research standardize` kept.
- New `codes [CODE...]`.

Acceptance checks
- `soase-validator --help` lists init, config, validate, manifest, research, codes and no `versions`; `config --help` lists only `show`; `manifest --help` lists only `sync`.
- `init --reference-root R --user --no-prompt` writes `defaultReferenceRoots` in the user file and warns about an unusable root.
- `config show` output contains the audit status of every Game Version.
- `validate --min-severity error` prints only errors; with `--fail-on warning` and `--min-severity error` the exit status ignores hidden warnings.
- `codes` prints every code with severity, title and explanation; `codes SOASE-V02` prints one; an unknown code is named on stderr and the exit status is 0.
- The `SOASE-C02` hint in `engine/chainindex.py` names `soase-validator init --reference-root`.

## FEAT-004: Docs and changelog

Deliverables
- README CLI, MCP and Diagnostic codes sections match the code; the Diagnostic codes section states the severity philosophy.
- Identical 0.4.0 changelog entries in `README.md` and `vscode-extension/README.md`, in Keep a Changelog groups, listing every removed or renamed MCP tool and CLI command and the auto-approve warning. Released entries untouched.
- Steering mentions of removed tools and commands corrected.

Acceptance checks
- `uv run pytest tests/test_code_catalogue.py -q` passes, including the check that the README quotes each severity description.
- A script comparing the 0.4.0 sections of the two READMEs reports no difference.
- No remaining mention of `validate_file`, `validate_directory`, `field_help`, `list_entity_types`, `manifest_check`, `set_reference_root`, `config set-reference-root`, `manifest check`, `soase-validator versions` or the `complete` tool outside changelog "Removed" lines and released entries.
- `git diff` shows no BOM and no line-ending churn.

## Final steps (not features)

- Cross-FEAT verification: full `ruff check`, `ruff format --check` and `pytest` with `SOASE_REFERENCE_ROOT_REBELLION_198` set (golden test runs).
- Extension: `npm run compile`, `npm run lint`, `npm run test`, `npm run package` in `vscode-extension/` produce `dist/soase-validator-0.4.0.vsix`.
- Final report lists the drafted explanations, codes with no established cause or fix, the error approach and the annotation of the report-writing `validate`.
