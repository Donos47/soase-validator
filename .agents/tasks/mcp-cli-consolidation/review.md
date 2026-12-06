# MCP and CLI consolidation for 0.4.0

The change collapses the MCP server to eight tools and the CLI to init, config show, validate, manifest sync, research standardize and codes. It adds a per-code explanation (explanation, cause, fix) to the Diagnostic catalogue and exposes it through `validate` results, a `diagnostic_codes` tool, a `soase://diagnostic-codes` resource, server instructions and the CLI `codes` command. `__version__` now comes from package metadata and the LSP, MCP and CLI report it. Docs and both 0.4.0 changelogs are updated.

Watch for: validate is annotated non-read-only with `destructive_hint=False` although `output_path` can overwrite a file (possible, a maintainer judgement already flagged in plan decision 9); a production `assert` in `describe` (confirmed, cosmetic).

**Verdict**: APPROVED

## High-level view

The MCP surface is exactly eight tools: validate, diagnostic_codes, describe, get_config, configure, edit_layers, manifest_sync and research_standardize. Server instructions, annotations and `version=__version__` are set. `validate` takes a file or directory, optional unsaved `text`, `output_path` and `min_severity`, and returns `files`, `summary` and a `codes` legend. Failures are signalled by raising, and a decorator converts `ValueError` to `ToolError` so the SDK shows the message to the agent.

The CLI matches the brief. `init --user`, `config show` (with versions), `validate --min-severity/--fail-on`, `manifest sync`, `research standardize` and `codes` exist. `manifest check`, `config set-reference-root` and `versions` are gone. Manifest checking now lives in `validate`, and the tool description states which manifest codes a directory, a `.manifest` file and a mod file report.

Documentation is consistent. Both 0.4.0 changelog sections are line-identical, the old-to-new mapping tables are present, released entries are untouched, and only the removed tool names in stale-reference greps remain inside the migration tables and older changelog entries. No version numbers, lock files, `.kiro/specs` or machine-specific paths changed. Steering files were edited only for removed names, as plan decision 11 states.

<details>
<summary>Issues (2)</summary>

1. **validate annotation** (possible) — `validate` can overwrite a report file but carries `destructive_hint=False`. Decide whether `True` is more honest; plan decision 9 already flags this for the maintainer.
2. **Assert in describe** (confirmed, low) — `assert field is not None` in `mcp_server/app.py` is a type-narrowing assert in production code. Replace with a branch structure that narrows without `assert`, or leave.

</details>

<details>
<summary>Details</summary>

## Done-criteria check

The tool registry in `mcp_server/app.py` has eight `@server.tool` functions with the required names, `ToolAnnotations` on each, `instructions=_instructions()` and `version=SERVER_VERSION` (aliased to `__version__`). The CLI parser in `cli/main.py` registers `init` (with `--user`), `config show`, `validate` (with `--min-severity` and `--fail-on`), `manifest sync`, `research standardize` and `codes`. Searches of source, tests and both READMEs for `manifest check`, `set-reference-root`, `versions` and the old tool names find them only in the migration tables, the 0.4.0 Breaking note and released changelog entries.

`tests/test_code_catalogue.py` asserts that every code has a non-blank explanation, that cause and fix are `None` or non-blank, that severity descriptions cover every severity and that the README quotes them verbatim. The README table equals the catalogue. Per the FEAT records the suites passed; they were not re-run in this review, as instructed.

## validate annotations versus the overwrite edge

`validate` with `output_path` replaces an existing report file. The annotation says non-destructive and idempotent. The tool description states the overwrite, and the plan records this as a maintainer decision, so it does not block approval.

## Error signalling through ToolError

The SDK hides the message of any exception other than `ToolError`. The `_report_failures` decorator re-raises `ValueError` as `ToolError`, which keeps plan decision 7 and agent-visible messages. Other exceptions (for example a missing report directory raising `FileNotFoundError`) still return the SDK's generic message. This is unchanged behaviour and not a regression.

## Single-file manifest staleness

A single-file `validate` uses the Layer index built earlier in the server process, so M01 on a mod file can be stale until a directory validation refreshes it. The tool description and README say so. Behaviour is documented and tested.

</details>

<details>
<summary>File map</summary>

Full diff: `git -P diff 212c811..HEAD`.

- `src/soase_validator/mcp_server/app.py`: eight-tool server, instructions, annotations, new resource
- `src/soase_validator/cli/main.py`: consolidated commands, `--min-severity`, `init --user`, `codes`
- `src/soase_validator/engine/diagnostics.py`: explanations, causes, fixes, severity descriptions
- `src/soase_validator/engine/facade.py`, `engine/config.py`: `diagnostic_codes`, `code_legend`, `configure_project(user=)`
- `src/soase_validator/reports.py`: severity filter, legend helpers
- `src/soase_validator/__init__.py`, `lsp/server.py`: single version source
- `src/soase_validator/engine/chainindex.py`: updated Reference Root hint
- `tests/*`: rewritten for the new surfaces
- `README.md`, `vscode-extension/README.md`: docs and identical 0.4.0 changelogs
- `.kiro/steering/*`: removed tool names only
- `.agents/tasks/*`: plan, features, FEAT records, earlier catalogue report

</details>
