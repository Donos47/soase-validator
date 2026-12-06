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

The tool runs fully offline, on Windows, macOS and Linux, and never transmits
mod content. It is an unofficial community tool, not affiliated with or
endorsed by Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77.
See [Credits](#credits).

## What is validated

Text mod files are checked against bundled declarative Definitions. Supported
file types include `.entity` (by its `entityType`), `.galaxy`, `.brushes`,
`.sounddata`, `.str`, `.constants`, `.galaxyScenarioDef`, `.particle`,
`.explosiondata`, `.randomeventdefs`, `.starscapedata`, `.skyboxbackdropdata`,
`.asteroidDef`, `.groups`, `.planetItemTypeCount`, `.window` and
`.playerThemes`.

The checks cover:

- File structure: header, quoting and indentation.
- Keys: unknown keys, required keys, key order, duplicates and iterative count
  lines.
- Values: booleans, integers, decimals, colors, positions, coordinates,
  orientations and enumerated values.
- Game Version gates for fields, enum values and `entityType`.
- References between files, resolved across a Chain of Layers (base game,
  parent mods and the project).
- `*.manifest` files: files missing from the governing manifest, entries that
  match no file, count mismatches and duplicates.

Out of scope: Sins of a Solar Empire II, binary assets (`.mesh`, `.dds`,
`.ogg`), formatting and refactoring. Files in the binary format (first line
`BIN` or `BIN2`) are ignored.

### Game Versions

| Game Version | Id | Status |
| --- | --- | --- |
| Rebellion 1.98 | `rebellion-1.98` | audited (primary target, default) |
| Rebellion (gate level 194) | `rebellion-194` | unaudited, best-effort |
| Rebellion (gate level 193) | `rebellion-193` | unaudited, best-effort |
| Rebellion (gate level 185) | `rebellion-185` | unaudited, best-effort |
| Diplomacy | `diplomacy` | unaudited, best-effort |
| Entrenchment | `entrenchment` | unaudited, best-effort |
| Vanilla | `vanilla` | unaudited, best-effort |

A bare "Rebellion" means 1.98. Audited means the bundled rules were checked
against a Rebellion 1.98 base game copy. Unaudited versions use the same rules
with version gates applied and may report false errors or miss real ones. See
`docs/version-gates.md` for how files are matched to gate levels.

## Installation

### Prerequisites

Install [uv](https://docs.astral.sh/uv/). It provides `uvx`, which downloads and
runs the tool, and fetches Python 3.14 or later when none is available. The
tool is distributed from [GitHub](https://github.com/Donos47/soase-validator)
and is not published on PyPI.

### Command-line tool

Install the tool once so `soase-validator` is available on your `PATH`:

```
uv tool install git+https://github.com/Donos47/soase-validator
soase-validator --help
```

This also installs `soase-validator-lsp` and `soase-validator-mcp`. Update with
`uv tool upgrade soase-validator`.

To run it once without installing, prefix the command with `uvx --from`:

```
uvx --from git+https://github.com/Donos47/soase-validator soase-validator validate path/to/my-mod
```

The commands in [Command reference](#command-reference) assume the installed form. With
`uvx`, replace `soase-validator` at the start of each command with the `uvx`
line above.

### VS Code and Kiro extension

The extension in [`vscode-extension/`](vscode-extension/README.md) starts the
language server for you, exposes the settings in the editor and colors the
supported file types. It works in VS Code 1.131 or later and in Kiro, and
requires uv.

1. Download `soase-validator-<version>.vsix` from the latest
   [GitHub release](https://github.com/Donos47/soase-validator/releases), or
   [build it from source](vscode-extension/README.md#building-from-source).
2. Open the Extensions view, choose the `...` menu and select
   **Install from VSIX...**, then pick the file. In VS Code you can instead run
   `code --install-extension <file>.vsix`.
3. Open a SoaSE file.

See [`vscode-extension/README.md`](vscode-extension/README.md) for settings,
commands and troubleshooting.

### MCP server

The MCP server gives AI agents the same validation. Register it in your client
with the `uvx` command above. Each client needs uv on the machine where it runs.

#### VS Code with GitHub Copilot

Copilot reads MCP servers from a `mcpServers` object in one of two files:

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
Enter `uvx` with the arguments above. The workspace-root `.mcp.json`
destination appears in that flow only when the experimental
`chat.mcp.workspaceRootConfig.enabled` setting is on.

GitHub Copilot CLI reads the same `~/.copilot/mcp-config.json`, so one entry
serves both. To check the setup, ask Copilot to run the `get_config` tool.

#### Claude Code

```
claude mcp add --transport stdio soase-validator -- uvx --from git+https://github.com/Donos47/soase-validator soase-validator-mcp
```

The command writes to local scope (current project, private to you) by default.
Add `--scope user` for all your projects, or `--scope project` to write a
`.mcp.json` in the project root that you can commit. Place `--scope` before the
`--`. To write the project file by hand, use an `mcpServers` entry like the
Kiro one below.

Run `claude mcp get soase-validator` to check the connection. A server from
`.mcp.json` shows as pending approval until you run `claude` in the project and
approve it. Inside a session, `/mcp` shows the status of every server.

#### Kiro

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
`soase-validator init` yourself.

#### Other MCP clients

Run `soase-validator-mcp` over stdio and register it with the `uvx` command and
arguments shown above. The server writes only protocol messages to stdout and
logs to stderr.

## Configuration

Settings live in `soase.json` files. Create one with `init`:

```
soase-validator init --path . --game-version rebellion-1.98 --reference-root ~/path/to/sins-rebellion-reference
```

On a terminal, `init` prompts for anything you leave out. Pass `--no-prompt` to
skip prompts. Re-running `init` keeps keys that already hold a different value
unless you pass `--overwrite`. In MCP clients, use the `configure` tool. In the
VS Code extension, use the editor settings.

### Reference Roots

A Reference Root is the base game data directory for a Game Version. It is read
in place and never copied. This project does not distribute game files, so
supply your own copy:

```
soase-validator init --reference-root ~/path/to/sins-rebellion-reference --game-version rebellion-1.98
```

Add `--user` to store it as a default for every project. A root that does not
exist is still saved and reported with a warning. In the MCP `configure` tool,
use `reference_root` (and `user` for the user-level default).

A Reference Root is optional. Without one, parsing, structure, values and
version gates work as usual, and references are resolved against the Project and
the Layers you declare. A name that none of those Layers provides is reported as
`SOASE-R01`, so a reference to a base game file reports as unresolved until you
configure a Reference Root that provides it.

If a configured Layer or Reference Root directory is missing or unusable, the
Chain is incomplete. Unresolved references are then not reported, and a single
`SOASE-C03` notice per file lists the missing Layers. Manifest checks follow the
same rule: `validate` does not report a manifest entry that no Layer provides
(`SOASE-M02`), and adds the `SOASE-C03` notice to the `.manifest` file.

With a Reference Root and parent Layers configured, references resolve across the
whole Chain, the highest Layer winning, and manifest checks consider files and
manifests from every Layer.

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

### Where settings come from

Each setting is resolved on its own, highest precedence first:

1. The nearest project `soase.json`, then each one above it.
2. Environment variables: `SOASE_VALIDATOR_GAME_VERSION`,
   `SOASE_VALIDATOR_LANGUAGE` and `SOASE_REFERENCE_ROOT_<VERSION>` (for example
   `SOASE_REFERENCE_ROOT_REBELLION_198`).
3. Editor settings sent by the language client, using the same key names.
4. The user-level file `config.json` in the platform user configuration
   directory. It accepts the same keys, plus `defaultReferenceRoots` for a
   per-version default Reference Root.
5. Built-in defaults.

`soase-validator config show` prints every setting with its source, the
location of the user-level file, which Reference Roots exist on disk, the
configuration files in use and the resolved Chain.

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

The defaults are the most common base game value for each tier:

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
from the next source in the precedence order above, or the default. This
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
the setting for its tier is reported as the information Diagnostic `SOASE-V10`
on its `Tier` line. Add `SOASE-V10` to `disabledCodes` to turn it off.

## Usage

### Command reference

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

- `init` creates or updates `soase.json`. With `--reference-root` and `--user`
  it stores the root as the user-level default instead, and writes the project
  `soase.json` only when you also pass another project option.
- `config show` prints the effective settings, the configuration files, the
  Chain, every Game Version with its audit status and the version gate tokens
  whose interpretation is unverified.
- `validate` checks files and directories. Without a `PATH`, it validates the
  directory given by `--path` (default: current). Run it on a project directory
  or a `.manifest` file to check manifests: a directory reports `SOASE-M01` to
  `SOASE-M04`, and a `.manifest` file reports `SOASE-M02` to `SOASE-M04` for
  that manifest, with `SOASE-M01` reported on the mod file the manifest does not
  list.
- `manifest sync` is a dry run that prints a diff. With `--write` it saves each
  changed manifest after copying the old one to `<name>.old`. It adds missing
  names and removes stale entries only with `--remove-stale`.
- `research standardize` sets the Research Cost Block of the research subjects
  in the Project Layer at `PATH` to the `research.tiers` settings. It is a dry
  run that prints the planned changes. With `--write` it saves each changed file
  after copying the old one to `<name>.old`. Parent Layers and Reference Roots
  are never changed. The exit status is 1, with nothing written, when a
  `research.tiers` setting is invalid, when the plan reports a problem, or when
  reading or writing fails, and 0 otherwise.
- `codes` prints the severity descriptions and, for each Diagnostic code (or
  only the codes you name), its title, explanation and, where known, its cause
  and fix.

`validate` output and exit status:

- Text output has one line per Diagnostic, `file:line:column: severity code
  message`, with one-based positions. `--format json` prints
  `{"diagnostics": [...]}` using the MCP fields (`file`, `line`, `column`,
  `severity`, `code`, `message`, `end_line`, `end_column`).
- `--game-version` applies when no `soase.json` or environment variable sets
  one.
- `--min-severity` keeps only Diagnostics at or above that severity, before
  printing, counting, the report and the exit status.
- The exit status is 1 when any Diagnostic is at or above the `--fail-on`
  severity (default `error`), 2 for a missing path, an unknown Game Version or
  a report that cannot be written, and 0 otherwise. Errors go to stderr.
- `--output FILE` writes a report in the chosen format and prints one summary
  line (files validated, error, warning and info counts, the report path). The
  report lists only files with findings. The JSON report holds
  `files_validated`, `files_with_findings`, `counts` (by severity), `by_code`
  and `files`; the text report has the Diagnostic lines followed by the counts
  line. An existing `FILE` is replaced without a prompt, and its directory must
  exist. A file outside every Mod Root (`SOASE-C05`) is reported but not counted
  as validated.

### Editor features

The language server (`soase-validator-lsp`) speaks LSP over stdio. It provides
diagnostics, completion, hover help, go-to-definition and a quick fix that adds
a file missing from its manifest.

Hovering a value that names a file shows the file that provides it. This covers
entity files and the other file types that name files, such as `.window`,
`.playerThemes`, `.galaxy`, `.galaxyScenarioDef`, `.constants`, `.starscapedata`,
`.particle` and `.sounddata`. Hovering a quoted name in a manifest of any type
shows the highest Layer that provides the file and, when a lower Layer provides
the same name, the Layer it overrides. A name that no Layer provides gets a
popup saying so, unless the Chain is incomplete. The file name in a popup links
to the file in the providing Layer and opens the same file as go-to-definition.

### MCP tools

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
result with the message. MCP diagnostics use one-based line and column numbers.

The server serves each structure Definition as a resource at
`soase://definitions/{structure}` and the severities and code catalogue at
`soase://diagnostic-codes`.

`validate` returns `files` (Diagnostics per file), `summary` (counts per
severity) and `codes` (the explanation of each code present in the result). A
directory path is validated recursively and `text` is rejected for it. A
single-file `validate` uses the Layer index built earlier by the running server,
and a directory `validate` refreshes it, so validate the directory after adding
or removing files on disk. Manifest Diagnostics follow the same rules as the
CLI.

`validate` with `output_path` writes the same JSON report as
`soase-validator validate --format json --output`, replacing an existing file
(its directory must exist). The result holds `report` (the path),
`files_validated`, `files_with_findings`, `summary`, `by_code`, `top_files` (up
to 10 `{file, count}` entries, most findings first, ties by path) and `codes`.

## Diagnostic codes

Codes are stable. Hide a code with `disabledCodes`.

Severities mean:

- error: The game will likely crash when loading the file.
- warning: Significant, but the game will not always crash.
- info: Formatting, design deviations and style.

Run `soase-validator codes [CODE...]` or use the MCP `diagnostic_codes` tool for
each code's explanation and, where known, its cause and fix.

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

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## Credits

This project builds on the work of others. ZombiesRus5 and GoaFan77 have
given the maintainer permission to use their work here. Their works remain the
property of their authors. See also `NOTICE`.

- ZombiesRus5 wrote the Eclipse SoaSE plugin. The bundled Definitions in
  `src/soase_validator/definitions/` are converted from the plugin's XML
  Definitions, and the Engine follows the plugin's validation behaviour.
  Corrections made after conversion are recorded in `PROVENANCE.json`.
- GoaFan77 wrote the Sins manifest updater script. Its behaviour is
  incorporated in `manifest sync`.
- Stardock Entertainment and Ironclad Games created Sins of a Solar Empire.
  The file formats, names and rules this tool checks belong to the game. No
  game content is included here.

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
