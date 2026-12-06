# soase-validator

Java-free language tooling for Sins of a Solar Empire (Sins 1) mod files. It
validates mod files, offers completion, hover help and go-to-definition, and
checks and syncs `*.manifest` files. It reproduces the validation and
field-discovery features of the Eclipse SoaSE plugin for modern editors and AI
tools.

One shared Engine sits behind three thin front ends, so identical input gives
identical Diagnostics everywhere:

- `soase-validator-lsp`: a language server for editors.
- `soase-validator-mcp`: an MCP server for AI agents and MCP clients.
- `soase-validator`: a command-line tool (setup, configuration, validation,
  manifest sync, research costs and code explanations).

This is an unofficial community tool. It is not affiliated with or endorsed by
Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77. See
[Credits](#credits).

The tool runs fully offline and never transmits mod content.

## Game Versions and audit status

| Game Version | Id | Status |
| --- | --- | --- |
| Rebellion 1.98 | `rebellion-1.98` | audited (primary target, default) |
| Rebellion (gate level 194) | `rebellion-194` | unaudited, best-effort |
| Rebellion (gate level 193) | `rebellion-193` | unaudited, best-effort |
| Rebellion (gate level 185) | `rebellion-185` | unaudited, best-effort |
| Diplomacy | `diplomacy` | unaudited, best-effort |
| Entrenchment | `entrenchment` | unaudited, best-effort |
| Vanilla | `vanilla` | unaudited, best-effort |

A bare "Rebellion" means 1.98. Rebellion 1.98 files use the template format
`SinsArchiveVersion` 194, which is a file-format revision and not a game
version. Audited means the bundled rules were checked against a Rebellion 1.98
base game copy. Unaudited versions use the same rules with version gates
applied and may report false errors or miss real ones.

Run `soase-validator config show` to list the versions, their audit status and
any version gate tokens whose interpretation is unverified. The MCP `get_config`
tool returns the same lists.

A file whose first line is `TXT` has no `SinsArchiveVersion` and is validated
with the Rebellion 185 rules in a newer project (`.galaxy` files keep the
project's version); see `docs/version-gates.md`. Files in the binary format
(first line `BIN` or `BIN2`) are ignored.

Out of scope: Sins of a Solar Empire II, binary assets (`.mesh`, `.dds`,
`.ogg`), formatting and refactoring.

## What is validated

Text mod files are checked against bundled declarative Definitions. Supported
file types include `.entity` (by its `entityType`), `.galaxy`, `.brushes`,
`.sounddata`, `.str`, `.constants`, `.galaxyScenarioDef`, `.particle`,
`.explosiondata`, `.randomeventdefs`, `.starscapedata`, `.skyboxbackdropdata`,
`.asteroidDef`, `.groups`, `.planetItemTypeCount`, `.window` and
`.playerThemes`.

`.window` files are validated per screen file: an unknown or misplaced key is an
error, a missing key is a warning, and a `.window` file with no matching screen
Definition is reported as `SOASE-V09`. `.playerThemes` files are validated
against a closed set of keys.

The checks cover:

- File structure: header, quoting and indentation.
- Keys: unknown keys, required keys, key order, duplicates and iterative count
  lines.
- Values: booleans, integers, decimals, colors, positions, coordinates,
  orientations and enumerated values.
- Game Version gates for fields, enum values and `entityType`.
- References between files, resolved across a Chain of Layers.
- `*.manifest` files: files missing from the governing manifest, entries that
  match no file, count mismatches and duplicates.

## Install and run

The tool needs Python 3.14 or later and [uv](https://docs.astral.sh/uv/). It is
distributed from [GitHub](https://github.com/Donos47/soase-validator) and is not
published on PyPI.

```
uvx --from git+https://github.com/Donos47/soase-validator soase-validator --help
uvx --from git+https://github.com/Donos47/soase-validator soase-validator-lsp
uvx --from git+https://github.com/Donos47/soase-validator soase-validator-mcp
```

The tool runs on Windows, macOS and Linux.

## Command-line tool

```
soase-validator init [--path DIR] [--game-version V] [--reference-root DIR] [--user]
                     [--mod-root DIR] [--layer DIR] [--language L]
                     [--overwrite] [--no-prompt]
soase-validator config show [--path P]
soase-validator validate [PATH...] [--path DIR] [--game-version V] [--format text|json]
                         [--output FILE] [--min-severity error|warning|info]
                         [--fail-on error|warning|info]
soase-validator manifest sync [--path P] [--write] [--remove-stale]
soase-validator research standardize PATH [--write]
soase-validator codes [CODE...]
```

- `init` creates or updates `soase.json` and prompts for anything you leave out
  (see [Configuration](#configuration)). With `--reference-root` and `--user`
  it stores the root as the user-level default instead, and writes the project
  `soase.json` only when you also pass another project option.
- `config show` prints the effective settings, the configuration files, the
  Chain, every Game Version with its audit status and the version gate tokens
  that are unverified.
- To check manifests, run `validate` on a project directory or on a `.manifest`
  file. A directory reports `SOASE-M01` to `SOASE-M04`. A `.manifest` file
  reports `SOASE-M02` to `SOASE-M04` for that manifest, and `SOASE-M01` is
  reported on the mod file that the manifest does not list.
- `manifest sync` is a dry run that prints a diff. With `--write` it saves each
  changed manifest after copying the old one to `<name>.old`. It adds missing
  names and removes stale entries only with `--remove-stale`.
- `research standardize` sets the Research Cost Block of the research subjects
  in the Project Layer at `PATH` to the `research.tiers` settings (see
  [Research costs](#research-costs)). It is a dry run that prints the planned
  changes. With `--write` it saves each changed file after copying the old one
  to `<name>.old`. Parent Layers and Reference Roots are never changed. The exit
  status is 0 when the costs are already standard, after a dry run and after a
  successful write. It is 1, with nothing written, when a `research.tiers`
  setting is invalid, when the plan reports a problem, or when reading or writing
  fails.

- `codes` prints the severity descriptions and, for each Diagnostic code (or
  only the codes you name), its title, explanation and, where known, its cause
  and fix. An unknown code is named on stderr and the exit status stays 0.

- `validate` checks files and directories with the same Engine as the MCP
  `validate` tool, so the Diagnostics are identical.

  Text output has one line per Diagnostic, `file:line:column: severity code
  message`, with one-based positions. `--format json` prints
  `{"diagnostics": [...]}` using the MCP fields (`file`, `line`, `column`,
  `severity`, `code`, `message`, `end_line`, `end_column`). Without a `PATH`,
  the directory given by `--path` (default: current) is validated.
  `--game-version` applies when no `soase.json` or environment variable sets
  one. `--min-severity` keeps only Diagnostics at or above that severity. It
  applies before printing, counting, the report and the exit status, so a
  `--fail-on` below `--min-severity` never triggers. The exit status is 1 when
  any Diagnostic is at or above the `--fail-on` severity (default: `error`, so warnings and info do not fail
  the run), 2 for a missing path, an unknown Game Version or a report that
  cannot be written, and 0 otherwise. Errors go to stderr.

  `--output FILE` writes a report to `FILE` in the chosen format and prints one
  summary line (files validated, error, warning and info counts, the report
  path). The exit status is the same as without `--output`. The report lists
  only files with findings. The JSON report holds `files_validated`,
  `files_with_findings`, `counts` (by severity), `by_code` and `files`; the text
  report has the Diagnostic lines followed by the counts line. A file outside
  every Mod Root (`SOASE-C05`) is reported but not counted as validated. An
  existing `FILE` is replaced without a prompt, and its directory must exist.
  A report inside a Mod Root is not validated on later runs, because its
  extension is not a game file type.

## Configuration

Settings live in `soase.json` files. Create one with `init`:

```
soase-validator init --path . --game-version rebellion-1.98 --reference-root ~/path/to/sins-rebellion-reference
```

On a terminal, `init` prompts for anything you leave out. Pass `--no-prompt` to
skip prompts. Re-running `init` keeps keys that already hold a different value
unless you pass `--overwrite`.

### Settings

| Key | Meaning | Default |
| --- | --- | --- |
| `gameVersion` | Game Version id from the table above | `rebellion-1.98` |
| `referenceRoots` | Object from Game Version id to the base game data directory | none |
| `modRoots` | Mod Root directories | nearest directory with a manifest |
| `layers` | Parent Layers, lowest first: directory paths or `@alias` entries | none |
| `aliases` | Object from alias name to directory | none |
| `language` | Localization folder name, such as `en` | `en` |
| `disabledCodes` | Diagnostic codes to hide, such as `SOASE-C03` | none |
| `numeric.integerStrict` | Reject integers written with a decimal point | `false` |
| `numeric.decimalAllowInteger` | Accept integers where decimals are expected | `true` |
| `manifest.unreferencedSeverity` | Severity of `SOASE-M02`: `error`, `warning` or `info` | `error` |
| `manifest.exemptUnlisted` | Patterns exempt from `SOASE-M01` | none |
| `manifest.exemptUnreferenced` | Patterns exempt from `SOASE-M02` | none |
| `reportOverrides` | Report Project files that override a lower Layer (`SOASE-C04`) | `false` |
| `suppressLimitedReferenceNotice` | Hide `SOASE-C03` | `false` |
| `research.tiers` | Research Cost Block values per research tier, 0 to 7 (see [Research costs](#research-costs)) | the base game values per tier |

Relative paths in a file resolve against the directory holding that file. A
leading `~` and `%VAR%`, `$VAR` and `${VAR}` references are expanded.

A parent Layer directory may carry its own `soase.json` with an `extends` list
of further Layers. Those are spliced beneath it, and cycles are reported as
`SOASE-C01`. The Chain is built only from configuration; the game's
`EnabledMods.txt` is never read.

### Research costs

`research.tiers` in `soase.json` sets the Research Cost Block that
`research standardize` writes for each research tier, 0 to 7. Each tier is an
object with these keys:

| Key | Meaning |
| --- | --- |
| `baseUpgradeTime` | `BaseUpgradeTime` |
| `perLevelUpgradeTime` | `PerLevelUpgradeTime` |
| `baseCost` | `BaseCost`, an object with `credits`, `metal` and `crystal` |
| `perLevelCostIncrease` | `PerLevelCostIncrease`, an object with `credits`, `metal` and `crystal` |

The defaults are the plugin's values, which equal the most common base game
value for each tier:

| Tier | `baseUpgradeTime` | `perLevelUpgradeTime` | `baseCost` (credits, metal, crystal) | `perLevelCostIncrease` (credits, metal, crystal) |
| --- | --- | --- | --- | --- |
| 0 | 40 | 5 | 400, 0, 25 | 100, 0, 25 |
| 1 | 45 | 5 | 600, 50, 100 | 100, 25, 25 |
| 2 | 50 | 5 | 800, 100, 175 | 100, 25, 25 |
| 3 | 60 | 5 | 1000, 150, 250 | 100, 25, 25 |
| 4 | 75 | 10 | 1200, 200, 325 | 100, 25, 25 |
| 5 | 90 | 10 | 1400, 250, 400 | 100, 25, 25 |
| 6 | 105 | 10 | 1600, 300, 475 | 100, 25, 25 |
| 7 | 120 | 10 | 1800, 350, 550 | 100, 25, 25 |

An override replaces only the keys it names. Every other key keeps the value
from the next source in the precedence order below, or the default. This
example changes the tier 2 base credits and the tier 3 upgrade time:

```json
{
  "research": {
    "tiers": {
      "2": { "baseCost": { "credits": 900 } },
      "3": { "baseUpgradeTime": 70 }
    }
  }
}
```

A tier or key that does not exist, a value that is not a number and a
`research` or `tiers` entry that is not an object are config problems. They
appear in `soase-validator config show`, and `research standardize` writes
nothing while one exists.

A research subject in the Project Layer whose Research Cost Block differs from
the setting for its tier is reported as the information Diagnostic
`SOASE-V10` on its `Tier` line. Add `SOASE-V10` to `disabledCodes` to
turn it off. `research standardize` uses the same comparison, so the
Diagnostic is gone for the files it writes.

### Where settings come from

Each setting is resolved on its own, highest precedence first:

1. The nearest project `soase.json`, then each one above it.
2. Environment variables: `SOASE_VALIDATOR_GAME_VERSION`,
   `SOASE_VALIDATOR_LANGUAGE` and `SOASE_REFERENCE_ROOT_<VERSION>` (for example
   `SOASE_REFERENCE_ROOT_REBELLION_198`).
3. Editor settings sent by the language client, using the same key names.
4. The user-level file `config.json` in the platform user configuration
   directory. `soase-validator config show` prints its exact location. It
   accepts the same keys, plus `defaultReferenceRoots` for a per-version
   default Reference Root.
5. Built-in defaults.

`soase-validator config show` prints every setting with its source, which
Reference Roots exist on disk, the configuration files in use and the resolved
Chain.

### Reference Roots

A Reference Root is the base game data directory for a Game Version, read in
place and never copied. Set one for a project:

```
soase-validator init --reference-root ~/path/to/sins-rebellion-reference --game-version rebellion-1.98
```

Add `--user` to store it as a default for every project. A root that does not
exist is still saved and reported with a warning.

### With and without a Reference Root

A Reference Root is optional. Without one, parsing, structure, values and
version gates work as usual, and references are resolved against the Project and
the Layers you declare. A name that none of those Layers provides is reported as
`SOASE-R01`, so a reference to a base game file reports as unresolved until you
configure a Reference Root that provides it. If a configured Layer or Reference
Root directory is missing or unusable, the Chain is incomplete: unresolved
references are not reported, and a single `SOASE-C03` notice per file lists the
missing Layers. The same holds for manifests: `validate` does not report a
manifest entry that no Layer provides (`SOASE-M02`), and adds the `SOASE-C03`
notice to a `.manifest` file. The manifest hover popup shows nothing for an entry that no
available Layer provides. With a Reference Root and parent Layers configured, references
resolve across the whole Chain, the highest Layer winning, and the manifest
checks of `validate` consider files and manifests from every Layer.

## Use from VS Code

This repository ships a VS Code extension in
[`vscode-extension/`](vscode-extension/README.md). It starts the language server
for you, exposes the `soase.json` settings in the editor and colors the
supported file types, including `.manifest` and text `.mesh` files (syntax
coloring follows token shape only and works without the language server).
Binary meshes are not opened as text by VS Code and are never validated. It works in VS Code 1.131 or later and in
Kiro, and it requires [uv](https://docs.astral.sh/uv/).

The extension is installed from a `.vsix` file, in VS Code and in Kiro:

1. Download `soase-validator-<version>.vsix` from the latest
   [GitHub release](https://github.com/Donos47/soase-validator/releases). If no release suits you, build it from
   source instead (see
   [Building from source](vscode-extension/README.md#building-from-source)).
2. Open the Extensions view, choose the `...` menu and select
   **Install from VSIX...**, then pick the file. In VS Code you can instead run
   `code --install-extension <file>.vsix`.
3. Install [uv](https://docs.astral.sh/uv/) if you have not yet, then open a
   SoaSE file.

See [`vscode-extension/README.md`](vscode-extension/README.md) for the full
installation steps, settings, commands and states.

The language server (`soase-validator-lsp`) speaks LSP over stdio. It provides
diagnostics, completion, hover help, go-to-definition and a quick fix that adds
a file missing from its manifest.

Hovering a value that names a file shows the file that provides it. This covers
references in entity files and in the other file types that name files, such as
`.window`, `.playerThemes`, `.galaxy`, `.galaxyScenarioDef`, `.constants`,
`.starscapedata`, `.particle` and `.sounddata`. Hovering a quoted name in a
manifest shows the Layer that provides that entry.
Manifest popups work for every manifest type (entity, brush, galaxy,
playerPictures, playerThemes and skybox). The popup names the highest Layer that
provides the file and, when a lower Layer provides the same name, the Layer it
overrides. A name that no Layer provides gets a popup saying so, unless the
Chain is incomplete. The file name in a reference or manifest popup is a link to
the file in the providing Layer, and it opens the same file as go-to-definition.
When no file provides the name, the name is plain text.
Names of brush animations have no popup yet.

## Use the MCP server from VS Code and GitHub Copilot

The MCP server needs [uv](https://docs.astral.sh/uv/) on the machine where
Copilot runs. Copilot in VS Code reads MCP servers from a `mcpServers` object in
one of two files:

| Scope | File |
| --- | --- |
| All your workspaces | `~/.copilot/mcp-config.json`, or `$COPILOT_HOME/mcp-config.json` when `COPILOT_HOME` is set |
| One workspace, shared through source control | `.mcp.json` in the workspace root |

Add this entry to the file you chose:

```json
{
  "mcpServers": {
    "soase-validator": {
      "type": "stdio",
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Donos47/soase-validator",
        "soase-validator-mcp"
      ],
      "tools": ["*"]
    }
  }
}
```

To add it from the editor instead, select the Copilot harness in a chat session,
run **Chat: Open Customizations**, open **MCP Servers** and choose **Add Server**.
Enter `uvx` with the arguments above and, for a personal install, pick
**Global > Copilot Global**. The workspace-root `.mcp.json` destination appears
in the guided flow only when the experimental
`chat.mcp.workspaceRootConfig.enabled` setting is on. You can always edit the
file by hand.

To check the setup, ask Copilot to run the `get_config` tool, and confirm in the
chat that the tool call happened. Approve tool calls as Copilot asks.

GitHub Copilot CLI reads the same `~/.copilot/mcp-config.json`, so one entry
serves both.

Older VS Code setups used `.vscode/mcp.json` or the profile `mcp.json` with a
top-level `servers` object. VS Code documents that format as the deprecated
Local harness format and does not read it directly for new Copilot
configurations. If you already have such an entry, it keeps working through
editor forwarding, but new installs should use the files above.

## Use the MCP server from Claude Code

Add the server with the `claude mcp add` command. The `--` separates Claude
Code's options from the command that starts the server:

```
claude mcp add --transport stdio soase-validator -- uvx --from git+https://github.com/Donos47/soase-validator soase-validator-mcp
```

By default the command writes to local scope, which applies to the current
project and stays private to you. Add `--scope user` to make the server
available in all your projects, or `--scope project` to write a `.mcp.json` in
the project root that you can commit. Place `--scope` before the `--`.

A project-scoped server can also be written by hand. Put this in `.mcp.json`:

```json
{
  "mcpServers": {
    "soase-validator": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Donos47/soase-validator",
        "soase-validator-mcp"
      ]
    }
  }
}
```

Run `claude mcp get soase-validator` to check the connection. A server from
`.mcp.json` shows as pending approval until you run `claude` in the project and
approve it. Inside a session, `/mcp` shows the status of every server.

## Use from Kiro

The VS Code extension described in [Use from VS Code](#use-from-vs-code) also
installs in Kiro from the same `.vsix` file: open the Extensions view, choose the
`...` menu, select **Install from VSIX...** and pick the file.

Kiro reads MCP servers from `.kiro/settings/mcp.json` in the workspace or from
the user-level settings file:

```json
{
  "mcpServers": {
    "soase-validator": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/Donos47/soase-validator",
        "soase-validator-mcp"
      ]
    }
  }
}
```

To start a new mod project, ask the agent to run the `configure` tool, or run
`soase-validator init` yourself. To add a Reference Root afterwards, use the
`configure` tool with `reference_root` (and `user` for a user-level default) or
`soase-validator init --reference-root <path>`.

## Use from other MCP clients

Run `soase-validator-mcp` over stdio and register it in the client with the
`uvx` command and arguments shown above. The server writes only protocol
messages to stdout and logs to stderr.

Tools:

| Tool | Purpose |
| --- | --- |
| `validate` | Validate a file or a directory (optionally from unsaved `text` for a file), including manifests; filter with `min_severity`; with `output_path`, write the JSON report there and return a summary |
| `diagnostic_codes` | Explain Diagnostic codes: severity, title, explanation, cause and fix |
| `describe` | Look up the Definitions: a field of a structure, a structure, or the `entityType` values of a Game Version |
| `get_config` | Effective configuration, the Chain, the Game Versions with audit status and the unverified gate tokens |
| `configure` | Set up `soase.json`, or with `user` set the user-level Reference Root |
| `edit_layers` | Add, remove, move or reorder parent Layers |
| `manifest_sync` | Plan, and with `write` apply, a manifest sync (dry run by default) |
| `research_standardize` | Plan, and with `write` apply, research cost standardization in the Project Layer (dry run by default) |

The server sends instructions to the client that define Layer, Chain, Reference
Root and Mod Root, state what each severity means and give the order
`get_config`, `validate`, then `describe` and `diagnostic_codes` to fix
findings. It also marks each tool as read-only or not and as destructive or
not. A tool that fails raises an error, which the client receives as an error
result with the message.

The server serves each structure Definition as a resource at
`soase://definitions/{structure}` and the severities and code catalogue at
`soase://diagnostic-codes`. MCP diagnostics use one-based line and column
numbers.

`validate` returns `files` (Diagnostics per file; a file path gives one entry),
`summary` (counts per severity) and `codes` (the severity, title, explanation,
cause and fix of each code present in the result). A path that is a directory
is validated recursively, and `text` is rejected for a directory. On a
directory, `validate` reports the manifest Diagnostics `SOASE-M01` to
`SOASE-M04`. On a `.manifest` file it reports `SOASE-M02` to `SOASE-M04` for
that manifest, and `SOASE-M01` appears on the mod file that is not listed.
`min_severity` (`error`, `warning` or `info`) drops findings below it before
the counts and the report. A single-file `validate` uses the Layer index built
earlier by the running server, and a directory `validate` refreshes it, so
validate the directory after adding or removing files on disk.

`validate` with `output_path` writes the same JSON report as
`soase-validator validate --format json --output`, replacing an existing file
(its directory must exist, otherwise the call fails). The result holds `report`
(the path), `files_validated`, `files_with_findings`, `summary`, `by_code`,
`top_files` (up to 10 `{file, count}` entries, most findings first, ties by
path) and `codes`.

## Diagnostic codes

Codes are stable. Hide a code with `disabledCodes`.

Severities mean:

- error: The game will likely crash when loading the file.
- warning: Significant, but the game will not always crash.
- info: Formatting, design deviations and style.

Run `soase-validator codes [CODE...]` or use the MCP `diagnostic_codes` tool for
each code's explanation and, where known, its cause and fix. `validate` results
from the MCP server carry the explanation of every code they contain.

| Code | Severity | Meaning |
| --- | --- | --- |
| `SOASE-P01` | error | Missing or invalid file header (TXT or TXT2) |
| `SOASE-P02` | error | `SinsArchiveVersion` value is not an integer |
| `SOASE-P03` | warning | Unrecognised `SinsArchiveVersion` for the game version |
| `SOASE-P04` | error | Line could not be parsed and was skipped |
| `SOASE-P05` | warning | Unterminated quoted string |
| `SOASE-V01` | error | Unknown `entityType` for the game version |
| `SOASE-V02` | error | Unknown key for the structure |
| `SOASE-V03` | error | Iterative count mismatch or limit exceeded |
| `SOASE-V04` | error | Required field missing |
| `SOASE-V05` | error | Invalid value for the field |
| `SOASE-V06` | error | Key out of the declared order |
| `SOASE-V07` | error | Duplicate key in a block |
| `SOASE-V08` | info | Unexpected indentation |
| `SOASE-V09` | warning | No screen Definition for the file name |
| `SOASE-V10` | info | Research costs differ from the configured tier costs |
| `SOASE-R01` | warning | Unresolved reference |
| `SOASE-C01` | warning | Circular layer dependency |
| `SOASE-C02` | warning | Layer missing or unusable |
| `SOASE-C03` | info | Reference checks limited by missing Layers |
| `SOASE-C04` | info | Project file overrides a file of a lower Layer |
| `SOASE-C05` | warning | File is outside every Mod Root; it was not validated |
| `SOASE-M01` | warning | File not listed in governing manifest |
| `SOASE-M02` | error | Manifest entry matches no file in any Layer |
| `SOASE-M03` | error | Manifest count differs from the listed names |
| `SOASE-M04` | info | Duplicate manifest entry |
| `SOASE-D01` | warning | Definition load problem |
| `SOASE-X01` | error | Internal error; results may be partial |

Families: `P` parser, `V` validator, `R` reference, `C` chain and
configuration, `M` manifest, `D` Definition load, `X` internal.
`SOASE-M02` severity is configurable through `manifest.unreferencedSeverity`.

## Changelog

Newest first. Releases without a date are not yet published.

### 0.4.0 - 2026-12-06

#### Added

- `validate --fail-on error|warning|info` sets the lowest severity that makes the exit status 1. The default is `error`.
- `validate --min-severity error|warning|info` keeps only Diagnostics at or above that severity in the output, the counts, the report and the exit status.
- `soase-validator codes [CODE...]` and the MCP `diagnostic_codes` tool explain Diagnostic codes: severity, title, explanation and, where the repository establishes them, cause and fix. The MCP `soase://diagnostic-codes` resource serves the same catalogue, and every MCP `validate` result carries the explanation of the codes it contains.
- The MCP `describe` tool looks up a field, a structure or the `entityType` values of a Game Version.
- The MCP server sends instructions that define Layer, Chain, Reference Root and Mod Root, state what each severity means and give the order in which to use the tools. Every tool carries annotations that mark it as read-only or not, destructive or not, idempotent or not.
- `soase-validator init --user` and the MCP `configure` tool with `user` store the Reference Root as the user-level default.
- `soase-validator config show` and the MCP `get_config` tool list the Game Versions with their audit status and the unverified version gate tokens.

#### Changed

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

#### Removed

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

#### Fixed

- `soase-validator --version` and the MCP server report the installed package version. The language server, the MCP server and the CLI read it from one source.

### 0.3.5 - 2026-12-06

#### Added

- Show a SoaSE file icon for every supported file type in the VS Code file explorer and editor tabs. File icon themes that define their own icon for an extension keep theirs.

### 0.3.4 - 2026-12-04

#### Fixed

- Validate `SteamMainMenuScreen.window` instead of reporting `SOASE-V090`. It uses the `MainMenuScreen` keys plus an optional `hasUpdateButton`; the privacy policy, GDPR and text entry keys are optional in it.
- Accept the `EnergyDamageAsDamageTarget` `buffEntityModifierType` and the `Smuggler` `linkedPlanetUpgradeType`.
- Resolve `.mp3` and `.wav` sound files, as well as `.ogg`, for sound file names.

### 0.3.3 - 2026-12-04

#### Added

- Report a `TXT2` file that has no `SinsArchiveVersion` line as `SOASE-V040` on its header line. `TXT` files are not reported.

#### Fixed

- Accept the `RestoreAntiMatterPerc` instant action, which takes `instantActionTriggerType`, `delayTime` and `antiMatterPerc` like `RestoreHullPointsPerc`.
- Name every selector value that defines an unknown key in the `SOASE-V020` hint, instead of only the first one, and say when the selector value used selects no branch.

### 0.3.2 - 2026-12-04

#### Fixed

- Accept a key that several selected branches declare once per declaration. The second `buffType` of an Ability, in the `aiUseTime` branch, in the `aiUseTargetCondition` `HasBuff` branch or in both, no longer gives `SOASE-V070`, and a `DoDamage` with the `OnDamageTaken` trigger no longer gives `SOASE-V060` for its own `damageType`.
- Accept the player names of the Chain's `GalaxyScenarioDef` as the `owner` of a planet in a `.galaxy` file. A name that no player block and no `GalaxyScenarioDef` declares is now reported as `SOASE-R010` instead of `SOASE-V050`.
- Ignore files in the binary format: a file whose first line is `BIN` or `BIN2` is not parsed and gives no Diagnostics.
- Validate files with a `TXT` header, other than `.galaxy`, with the Rebellion 185 rules when the project is newer. Fields added in Rebellion 193, such as the minor faction fields of `SpawnShipsAtPlanet`, are no longer reported as missing in them.

#### Changed

- `damageType` directly after the `OnDamageTaken` trigger is accepted for `ConvertDamageToAntiMatter` only.

### 0.3.1 - 2026-12-04

#### Added

- Report a research subject in the Project Layer whose costs differ from the settings for its tier as the information Diagnostic `SOASE-V100`.
- Report unresolved names (`SOASE-R010`) for values that name a file in `.playerThemes`, `.window`, `.galaxy`, `.galaxyScenarioDef`, `.constants`, `.starscapedata`, `.particle` and `.sounddata` files. The keys `browseName`, `browseDescription`, `browsePictureName`, `textureAnimationName` and `alternateGroup` give popups and links only.
- Resolve the names of fonts (`Font/*.font`), pipeline effects (`PipelineEffect/*.fx`) and texture animations (`TextureAnimations/*.texanim`) as references.
- Hover and completion inside block Definitions (`.window` screens and `.playerThemes`), and hover for particle emitter contents.

#### Fixed

- Hover popups with a link and go-to-definition for `.playerThemes` texture names.
- Hover popups with a link and go-to-definition for `.window` brush, string id, font and entity names.
- Hover popups with a link and go-to-definition for the file-naming values of `.galaxy`, `.galaxyScenarioDef`, `.constants`, `.starscapedata`, `.particle` and `.sounddata` files.

### 0.3.0 - 2026-12-04

#### Added

- Validate `.window` files with a Definition for each screen file. A `.window` file with no matching screen Definition is reported as `SOASE-V090`.
- Validate `.playerThemes` files against a closed set of keys.
- Syntax coloring in VS Code for `.window`, `.playerThemes`, `.manifest` and text `.mesh` files.
- Hover popups on every manifest type that name the Layer providing the entry.
- Clickable file names in reference and manifest popups that open the file in the providing Layer.
- `research.tiers` settings for the Research Cost Block of each research tier.
- The `research standardize` command and the `research_standardize` MCP tool, which set research costs in the Project Layer (dry run by default).

#### Changed

- `.mesh` files are never validated.

#### Fixed

- `SOASE-M020` is no longer reported for manifest entries when the Chain is incomplete.
- `SOASE-C030` is reported on manifest files when the Chain is incomplete.

#### Security

- Updated development dependencies of the VS Code extension to resolve the critical `cross-spawn` advisory.

### 0.2.1 - 2026-11-10

#### Added

- `versions` lists the Game Version gate tokens that the Rebellion 1.98 data cannot verify, with the readings documented in `docs/version-gates.md`.

#### Changed

- The packaged VS Code README names ZombiesRus5 and records the permission for the credited works.

#### Fixed

- `SOASE-M010` is no longer reported for base game entity and galaxy files that the base game manifests leave unlisted.

### 0.2.0 - 2026-11-08

#### Added

- Syntax coloring in VS Code for supported SoaSE files, using a TextMate grammar that works without the language server.

#### Fixed

- A Texture name written as `.dds` or `.tga` resolves to the file with the other extension in `Textures`.
- Removed an invalid member from the Galaxy `recommendedGameType` values.

### 0.1.1 - 2026-11-10

#### Added

- A `NOTICE` file crediting ZombiesRus5, GoaFan77, Stardock Entertainment and Ironclad Games.
- The VS Code extension icon.

#### Changed

- `LICENSE` states the scope of the MIT License.

### 0.1.0 - 2026-11-08

Beta release candidate.

#### Added

- The Engine, the `soase-validator` command-line tool, the `soase-validator-lsp` language server and the `soase-validator-mcp` MCP server.
- Validation of text mod files against bundled Definitions, reference resolution across a Chain of Layers, manifest check and sync, and completion, hover and go-to-definition.
- A VS Code extension that starts the language server through `uvx`, exposes the `soase.json` settings in the editor, and works in VS Code 1.131 or later and in Kiro.
## Game files

This project does not distribute game assets or base game files. To resolve
references against the base game, supply your own copy of the game data as a
Reference Root. The files are read in place and are never copied or sent
anywhere.

## Development

```
uv venv
uv sync
uv run ruff check
uv run ruff format --check
uv run pytest
uv run pip-audit
```

Tests that need game files read the Reference Root from configuration or from
`SOASE_REFERENCE_ROOT_<VERSION>` and skip when it is absent.

## Credits

This project builds on the work of others. ZombiesRus5 and GoaFan77 have
given the maintainer permission to use their work here. Their works remain the
property of their authors. See also `NOTICE`.

- ZombiesRus5 wrote the Eclipse SoaSE plugin. Its Definitions and validation
  behaviour are what this project reproduces. The bundled Definitions in
  `src/soase_validator/definitions/` are converted from the plugin's XML
  Definitions, and the Engine follows the plugin's validation behaviour.
  Corrections made after conversion are recorded in `PROVENANCE.json`.
- GoaFan77 wrote the Sins manifest updater script. Its behaviour is
  incorporated in `manifest sync`.
- Stardock Entertainment and Ironclad Games created Sins of a Solar Empire.
  The file formats, names and rules this tool checks belong to the game. No
  game content is included here.

This is an unofficial community tool. It is not affiliated with or endorsed by
Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77.

## License

The project's original code is released under the MIT License (see
`LICENSE`). That license does not cover the third-party works credited above:
the ZombiesRus5 Definitions and behaviour from which the bundled Definitions
are derived, the GoaFan77 manifest updater script behaviour, and Sins of a
Solar Empire itself, which remains the property of its owners. ZombiesRus5 and
GoaFan77 have given the maintainer permission to use their work in this
project, and those works remain the property of their authors. The MIT License
covers only the project's original code. `NOTICE` lists the third-party
attribution.
