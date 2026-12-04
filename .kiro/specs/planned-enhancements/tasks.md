# Implementation Plan: planned-enhancements

## Overview

Five changes in the order the requirements give: file types and Definitions, manifest popups, links, then research costs. Each part starts with a read-only survey where the requirement needs evidence. The Python and extension work is independent until the final checkpoint.

Conventions for every task:

- Follow `design.md` for names, signatures and file paths. A task that needs to deviate stops, reports, and updates `design.md` in the same change.
- Evidence (reference-verification rule): read the Reference Root first (`SOASE_REFERENCE_ROOT_REBELLION_198`), then the Known-Good Mods where a task says so, then `reference/zombiesrus5-xml-definitions/`, then the plugin jar notes. Cite file kind, keys, shapes and counts in the task summary. Rules the evidence does not settle are raised with the user and not guessed. Survey output goes to `reference/`.
- Never copy game or mod files into the repo, tests, fixtures or docs. Never write machine-specific paths into source, tests, docs or `PROVENANCE.json`; use placeholders such as `~/path/to/sins-rebellion-reference`.
- Python style, comments and docstring rules are in `tech.md`. Run `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` before finishing a Python task. Extension tasks run `npm run compile`, `npm run lint` and `npm run test` in `vscode-extension/`.
- Use `get_diagnostics` before ad hoc scripts for JSON, Python and TypeScript checks. Temporary scripts live in the system temp folder and are deleted afterwards.
- PowerShell 5.1: chain with `;` or `if ($?)`, never `&&`.
- Commit each task separately with a Conventional Commits message after building and testing. Never push.
- Task statuses in this file are changed only by the orchestrator.

## Tasks

- [x] 1. Survey `.window`, `.playerthemes` and `.mesh`
  - [x] 1.1 Survey the Reference Root
    - Write a read-only script that tallies, per extension, the line shapes, keys, value shapes and counts for `.window`, `.playerthemes` and text `.mesh`, and records how many `.mesh` files are binary
    - Write notes to `reference/window-playerthemes-survey.md`
    - _Requirements: 1.3, 1.4, 3.1_
  - [x] 1.2 Survey the Known-Good Mods
    - Run the same script over the two mods the maintainer named, read in place, and record only shapes the Reference Root does not show, naming each mod and not its path
    - Check `reference/zombiesrus5-xml-definitions/` and the plugin notes for an equivalent Definition
    - Stop and report any key, shape or range the sources do not settle
    - _Requirements: 1.3, 1.6_

- [x] 2. Extension registration and highlighting
  - [x] 2.1 Register the new types
    - Add `.window`, `.playerthemes`, `.manifest` and `.mesh` to the `soase` language in `vscode-extension/package.json`; leave activation events and the Grammar binding as they are
    - Bump the Extension minor version in `package.json` and `package-lock.json` with `npm version --no-git-tag-version minor`; read both files and `git status` first and keep existing changes
    - _Requirements: 1.1, 2.1, 3.1_
  - [x] 2.2 Check the Grammar against the surveyed shapes
    - Add Grammar unit tests with synthetic, real-shaped lines for each new type, including a manifest
    - Extend the Grammar and its unit tests only for shapes the survey shows are uncolored
    - _Requirements: 1.1, 2.1, 3.1_
  - [x] 2.3 Verify binary `.mesh` handling
    - Confirm in VS Code that a binary `.mesh` is not opened as text; if it is, stop and report
    - _Requirements: 3.3_
  - [x] 2.4 Update README and the Extension README, rebuild the VSIX
    - Run `npm run package`, `npm audit` and the VSIX contents check
    - _Requirements: 1.1, 2.1, 3.1_
  - [ ]* 2.5 Write Grammar property tests for any extended shape
    - Only when 2.2 extended the Grammar; follow the existing Grammar property test file and its conventions
    - _Requirements: 1.1, 2.1, 3.1_

- [x] 3. Definitions for `.window` and `.playerthemes`
  - [x] 3.1 Write `window.json`
    - Hand-write the Definition from the survey with root structure `extension` `.window`; add the `PROVENANCE.json` entry (source, file kind, keys, shapes, counts, `verify` list)
    - Tests: loads with no `SOASE-D001`, real-shaped accepted examples, one rejected shape per rule
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6_
  - [x] 3.2 Write `player_themes.json`
    - As 3.1 for `.playerthemes`
    - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6_
  - [x] 3.3 Check front-end parity
    - Add a test that the CLI, MCP `validate_file` and the LSP conversion return identical Diagnostics for both types
    - Add a test that `.mesh` gets no Definition-based Diagnostics
    - _Requirements: 1.7, 3.2_
  - [x] 3.4 Bump the package version
    - Minor bump in `pyproject.toml`, `SERVER_VERSION` in `lsp/server.py` and `uv lock`
    - _Requirements: 1.2_

- [x] 4. Checkpoint: run the full Python and extension test suites and report

- [ ] 5. Manifest hover and unresolved entries
  - [x] 5.1 Confirm the existing manifest checks
    - Read `manifest_check` and `_manifest_hygiene`; record whether an entry with no providing Layer already gives a Diagnostic and whether the limited-check notice applies when a Layer is missing; add a code only if neither covers it
    - Record which `RefKind` each `*.manifest` in `manifest_rules.json` maps to, and which have none
    - _Requirements: 2.2, 2.3, 2.5, 2.6_
  - [x] 5.4 Fix manifest reporting on an incomplete Chain
    - Pass the Chain's `complete` flag into `manifest_check` and `_manifest_hygiene` (default True) and skip the unresolved-entry check (`SOASE-M020`) when it is False; emit the limited-reference-check notice (`SOASE-C030`) for `.manifest` files in `validate_file`, honouring `suppress_limited_notice`; no new code
    - Tests: incomplete Chain gives no M020 and one C030 for a manifest; a complete Chain is unchanged; `manifest sync` output is unchanged
    - Findings and line references are in `reference/manifest-hover-findings.md`
    - _Requirements: 2.2, 2.6_
  - [x] 5.2 Implement `manifest_hover`
    - Add the function in `engine/manifests.py` using file-existence resolution across Layers for every manifest type with a rule, and the dispatch in `Engine.hover` for `.manifest`
    - Tests: resolved name, name overridden in a higher Layer, unresolved name, no chain, one manifest of each type
    - _Requirements: 2.4, 2.5_

- [ ] 6. Clickable links
  - [x] 6.1 Add the link helper and use it in both popups
    - Entity-reference popup and manifest popup build `[name](file-uri)`; plain text when the file is unresolved
    - Tests: link equals the go-to-definition target; no path in prose; plain text when unresolved
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_
  - [ ]* 6.3 Write property test for popup and go-to-definition agreement
    - Property 5: a manifest hover and go-to-definition resolve to the same file
    - _Requirements: 2.4, 2.5, 4.2, 4.3_

- [x] 7. Checkpoint: run the full Python and extension test suites and report

- [x] 8. Research costs
  - [x] 8.1 Survey research subjects
    - Tally the Research Cost Block keys and values per research tier in the Reference Root, and read the plugin's research cost settings from the jar (class files only); record in `reference/research-cost-survey.md` and `reference/plugin-bytecode-findings.md`
    - Stop and report if the base game has no single value set per tier
    - _Requirements: 5.1, 5.2_
  - [x] 8.2 Add the settings
    - `ResearchPrefs` and `ResearchTierCost` in `config.py`, parsed under `research.tiers`, defaults from the survey, `ConfigProblem` on invalid values, shown by `config show`
    - Tests: defaults, partial override, invalid value, precedence
    - _Requirements: 5.1, 5.3, 5.7_
  - [x] 8.3 Implement the plan and apply functions
    - `engine/research.py` with `research_plan` and `research_apply`, Engine wrappers, Project Layer only, backups and atomic writes
    - Tests: real-shaped subject files, no change when already standard, dry run writes nothing, parent Layer files untouched
    - _Requirements: 5.4, 5.5, 5.6_
  - [x] 8.4 Add the CLI command
    - `research standardize <path> [--write]`, exit non-zero and no writes on invalid settings
    - _Requirements: 5.4, 5.6, 5.7_
  - [x] 8.5 Add the MCP tool
    - `research_standardize(path, write=False)`, calling the same Engine functions as the CLI
    - _Requirements: 5.8_
  - [x] 8.6 Document this change and settle the version
    - Make all remaining documentation changes in this one task so no other task edits the READMEs. Cover, in the root `README.md`, `vscode-extension/README.md` and any settings documentation:
      - manifest hover popups on every manifest type, naming the Layer that provides each entry
      - clickable file links in reference and manifest popups
      - the incomplete-chain manifest behavior: no unresolved-entry report, and the `SOASE-C030` notice on manifests
      - the `research.tiers` settings in `soase.json` and their defaults
      - the `research standardize` command (dry run by default, `--write`, backups) and the `research_standardize` MCP tool
    - Standardize the version at 0.3.0 for everything published: `pyproject.toml`, `SERVER_VERSION` in `src/soase_validator/lsp/server.py`, `uv.lock`, `vscode-extension/package.json` and `vscode-extension/package-lock.json`
    - All of these are already at 0.3.0, so confirm they agree and make no further bump
    - 0.3.0 has not been released, so if a published surface changed after the 0.3.0 VSIX was built, rebuild `dist/soase-validator-0.3.0.vsix` with `npm run package`
    - _Requirements: 2.4, 4.1, 4.2, 5.9_
  - [ ]* 8.7 Write property tests for plan and apply
    - Properties 1, 2, 3 and 6: idempotence, Project Layer only, cost block only, dry run writes nothing
    - _Requirements: 5.4, 5.5, 5.6_
  - [ ]* 8.8 Write property test for front-end agreement
    - Property 4: the CLI and the MCP tool return the same plan
    - _Requirements: 5.8_

- [x] 9. Final checkpoint
  - Run `ruff check`, `ruff format --check`, `pytest`, `pip-audit`, and the extension compile, lint and test; update the README "Future improvements" section to match what shipped, and report

- [x] 10. Resolve the critical npm audit finding
  - [x] 10.1 Fix the `cross-spawn` advisory in the Extension dev dependencies
    - Identify the dependency path to the critical `cross-spawn` finding (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh) with `npm ls cross-spawn` and `npm audit`
    - Resolve it without a breaking change to the Extension's build and test tooling: prefer updating the parent dev dependency (for example `eslint`) to a release that depends on a fixed `cross-spawn`, or an npm `overrides` entry to a fixed 7.x release if the parent range allows it; do not use `npm audit fix --force`
    - Check current versions on the npm registry, keep ranges that include the latest release, and keep `dependencies` at `vscode-languageclient` only
    - Run `npm audit` and report the remaining findings by severity; run `npm run compile`, `npm run lint`, `npm run test` and `npm run package`
    - The Extension version stays 0.3.0; rebuild `dist/soase-validator-0.3.0.vsix` because 0.3.0 has not been released
    - _Requirements: 5.9_

- [x] 11. Changelog and Future improvements
  - [x] 11.1 Update the README "Future improvements" section and add a changelog
    - Remove the completed items from "Future improvements" and keep only items that remain
    - Add a `## Changelog` section to the root `README.md` (Keep a Changelog layout: newest first, `Added`, `Changed`, `Fixed`, `Security` groups as they apply) if none exists
    - Backfill every earlier release from the git history and tags (`git tag`, `git log`, the version bumps in `pyproject.toml` and `vscode-extension/package.json`), keeping the Python package and the Extension entries distinct where their versions differ
    - Add the 0.3.0 entry: new file types and Definitions, manifest hover, links, incomplete-chain manifest fix, research settings, command and MCP tool, and the npm dependency security fix from task 10
    - Entries describe user-visible changes only; no task numbers, no survey counts, no machine paths
    - _Requirements: 5.9_
  - [x] 11.2 Merge the changelog releases and copy it into the Extension README
    - Merge the per-artefact entries into one entry per version number in the root `README.md` Changelog, with no Python package versus VS Code extension split; where the two artefacts have different dates for the same version, use one date and say which in the report
    - Keep the 0.3.0 entry as Unreleased and include the `cross-spawn` security fix
    - Add the same changelog to `vscode-extension/README.md` as a `## Changelog` section, kept identical in content to the root README
    - Rebuild `dist/soase-validator-0.3.0.vsix` with `npm run package`, since the Extension README is packaged and 0.3.0 has not been released
    - _Requirements: 5.9_
  - [x] 11.3 Mark 0.3.0 as released and rebuild the VSIX
    - Replace the Unreleased marker on the 0.3.0 changelog entry with today's date in both `README.md` and `vscode-extension/README.md`, keeping the two changelogs identical
    - Rebuild `dist/soase-validator-0.3.0.vsix` with `npm run package`, since the Extension README is packaged
    - _Requirements: 5.9_
## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP. All property-based tests (2.5, 6.3, 8.7, 8.8) are optional; the unit tests inside the core tasks are not.
- Each task references specific requirements for traceability.
- Surveys (1.1, 1.2, 5.1, 8.1) come before any rule they inform. A task that finds missing or contradictory evidence stops and reports.
- The 0.3.0 version bump for the Python package (3.4) and the Extension (2.1) is already done; task 8.6 confirms both match and makes the remaining documentation changes in one pass so tasks do not conflict on the READMEs.
- Task 2.4 and the Python tasks share no files, so the extension and Python work can run in parallel until the checkpoints.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "5.1", "8.1"] },
    { "id": 1, "tasks": ["1.2", "5.4", "8.2"] },
    { "id": 2, "tasks": ["2.1", "3.1", "5.2", "8.3"] },
    { "id": 3, "tasks": ["2.2", "3.2", "6.1", "8.4", "8.5", "8.7"] },
    { "id": 4, "tasks": ["2.3", "3.3", "8.8"] },
    { "id": 5, "tasks": ["2.4", "3.4", "2.5"] },
    { "id": 6, "tasks": ["4"] },
    { "id": 7, "tasks": ["6.3", "7"] },
    { "id": 8, "tasks": ["8.6"] },
    { "id": 9, "tasks": ["9"] },
    { "id": 10, "tasks": ["10.1"] },
    { "id": 11, "tasks": ["11.1"] },
    { "id": 12, "tasks": ["11.2"] },
    { "id": 13, "tasks": ["11.3"] }
  ]
}
```