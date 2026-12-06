# SoaSE Validator for VS Code

A VS Code extension for Sins of a Solar Empire (Sins 1) mod files. It starts the
[soase-validator](../README.md) language server and connects it to the editor,
so you get diagnostics, completion, hover help, go-to-definition and a quick fix
that adds a file missing from its manifest.

The extension is a thin wrapper. All validation, completion and configuration
logic lives in the `soase-validator` Engine behind the language server. The
extension registers the file types, finds `uvx`, starts the server over stdio,
forwards editor settings and offers commands to restart and inspect it.

This is an unofficial community tool. It is not affiliated with or endorsed by
Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77. See
[Credits](#credits).

The extension is installed from a `.vsix` file, downloaded from a GitHub release or
built from source. It is not published on the
Visual Studio Marketplace or Open VSX.

The extension covers the language server only. To give an AI agent access to
the validator through MCP in VS Code with GitHub Copilot, Claude Code or Kiro,
see the [main README](../README.md#use-the-mcp-server-from-vs-code-and-github-copilot).

## Supported files

The extension registers the language `soase` for these file extensions:
`.entity`, `.galaxy`, `.brushes`, `.sounddata`, `.str`, `.constants`,
`.galaxyScenarioDef`, `.particle`, `.explosiondata`, `.window`,
`.playerThemes`, `.manifest` and `.mesh`.

- `.window` files are validated per screen file. An unknown or misplaced key is
  an error, a missing key is a warning, and a `.window` file that matches no
  screen Definition is reported as `SOASE-V09`.
- `.playerThemes` files are validated against a closed set of keys.
- `.manifest` files are colored. Hovering a quoted entry name shows which Layer
  provides the file, and the Layer it overrides when a lower Layer provides the
  same name. This works for every manifest type (entity, brush, galaxy,
  playerPictures, playerThemes and skybox). An entry that no Layer provides gets
  a popup saying so. When a declared Layer is missing or unusable, an
  unresolved entry gets no popup and no unresolved-entry diagnostic, and the
  manifest carries the `SOASE-C03` notice. Manifest checks and sync are also
  available as
  `soase-validator validate` (on a project directory or a `.manifest` file) and
  `soase-validator manifest sync` from the command line.
- Hovering any value that names a file, in entity files and in `.window`,
  `.playerThemes`, `.galaxy`, `.galaxyScenarioDef`, `.constants`,
  `.starscapedata`, `.particle` and `.sounddata` files, shows the file that
  provides it.
- The file name in a reference popup or a manifest popup is a link to the file
  in the providing Layer. Selecting it opens the same file as go-to-definition.
  When no file provides the name, it is plain text.
- `.mesh` files are colored when the file is text. Binary meshes are not opened
  as text by VS Code, so they are never colored or validated.

The extension activates when you open one of these files, or open a folder that
contains a `soase.json` or a file of one of the types from `.entity` through
`.explosiondata`. Opening a `.window`, `.playerThemes`, `.manifest` or `.mesh`
file activates it too, because those open as the `soase` language. In an untrusted workspace the
server is not started, because the server command and the settings name
executables and file paths. It starts once you trust the workspace, without a
window reload.

## Syntax coloring

The extension colors the supported files with a TextMate grammar for the
language `soase`. The grammar assigns these categories and leaves the actual
colors to the active theme:

- key
- string
- number
- hex color
- boolean
- list punctuation (the `[` and `]` delimiters)
- the `=` operator

Coloring follows token shape only. The grammar looks at one line at a time and
does not know which key a value belongs to, so it never judges whether a value
is valid for its key. Definition-aware coloring is not provided; what the
Definitions accept is reported as diagnostics by the server.

Coloring works without the server. It is available in an untrusted workspace,
before the server has started and when `uvx` is not found.

Booleans are matched in any capitalization, so `TRUE`, `true` and `True` are all
colored as booleans. The server reports lowercase booleans, so a colored
boolean is not necessarily a valid one.

## Installing uv

The extension runs the server with `uvx`, which is part of
[uv](https://docs.astral.sh/uv/). Install `uv` by following the
[uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/).
The extension never downloads or installs `uv` itself.

Requirements on the `uv` side:

- `uv` must be able to provide Python 3.14 or later. `uvx` downloads a managed
  Python when none is available.
- Managed Python downloads must stay enabled in the `uv` configuration.
- No minimum `uv` version is required.

The extension looks for `uvx` (`uvx.exe` on Windows) in this order:

1. The setting `soase-validator.uvPath`, when it is not empty. If it does not
   name an existing executable file, `uvx` is reported as not found and no other
   location is searched.
2. The `PATH` of the VS Code process.
3. The per-user bin directory of the `uv` standalone installer: `~/.local/bin`
   on macOS and Linux, `%USERPROFILE%\.local\bin` on Windows.
4. The `bin` directory under `CARGO_HOME`, which defaults to `~/.cargo`.

`soase-validator.uvPath` must name `uvx` or `uvx.exe` itself, not `uv` and not
the directory that holds it, for example `~/path/to/uvx`. A leading `~` and
environment variable references are expanded.

If `uvx` is not found, the extension shows one error notification with the
actions "Open install instructions" and "Set uvPath", sets the status to
`error`, and writes every searched location to the output channel. After you
install `uv` or change the setting, run **SoaSE Validator: Restart Server**.

## Installing the .vsix

VS Code and Kiro both install extensions from a `.vsix` file. The
recommended way is to download a released `.vsix`. If you want an unreleased
change, or no release suits you, build one from source instead.

1. Download `soase-validator-<version>.vsix` from the latest
   [GitHub release](https://github.com/Donos47/soase-validator/releases). Use the
   newest release unless you need an older one.
   To build the file yourself, follow [Building from source](#building-from-source)
   and use the file it writes to `vscode-extension/dist/`.
2. Open the Extensions view.
3. Choose the `...` menu at the top of the view and select **Install from
   VSIX...**.
4. Pick the `.vsix` file. Reload the window if the editor asks you to.

In VS Code you can also install from a terminal:

```
code --install-extension <file>.vsix
```

The extension needs VS Code 1.131.0 or later and runs on Windows, macOS and
Linux. Kiro is a VS Code fork that reports VS Code 1.131.0 as its VS Code-compatible
version (Kiro 1.4.121), which meets this minimum, so the same `.vsix` installs in
Kiro through the Extensions view. The extension also needs [uv](#installing-uv)
to run the server; coloring works without it.

To update, install the newer `.vsix` the same way. A released version is never
rebuilt under the same number.

## Settings

Every setting id below starts with `soase-validator.`. For what each Server
Setting means, see the
[configuration section of the main README](../README.md#configuration). This
page does not repeat those meanings.

### Precedence

The nearest project `soase.json` takes precedence over the editor settings, and
so do the server's environment variables. The full order is in
[Where settings come from](../README.md#where-settings-come-from). The
extension sends only the settings you have set, under a `soase-validator`
section, and leaves paths unchanged. It does not read `soase.json` or the
user-level file, and does not interpret values. A setting whose value has the
wrong type is left out and reported once in the output channel.

Changing a Server Setting sends the new values to the running server without a
restart. Editing `soase.json` or the user-level file needs no action either,
because the server watches those files.

### Server Settings

These are forwarded to the server, using the `soase.json` key names:

- `soase-validator.gameVersion`
- `soase-validator.referenceRoots`
- `soase-validator.modRoots`
- `soase-validator.layers`
- `soase-validator.language`
- `soase-validator.disabledCodes`
- `soase-validator.numeric.integerStrict`
- `soase-validator.numeric.decimalAllowInteger`
- `soase-validator.manifest.unreferencedSeverity`
- `soase-validator.manifest.exemptUnlisted`
- `soase-validator.manifest.exemptUnreferenced`
- `soase-validator.reportOverrides`
- `soase-validator.suppressLimitedReferenceNotice`

The research cost settings (`research.tiers`) are not an editor setting. Set
them in `soase.json`; see
[Research costs](../README.md#research-costs). The command
`soase-validator research standardize <path> [--write]` and the MCP tool
`research_standardize` apply them, and the extension has no command for it.

Layer aliases (`aliases`) are not an editor setting. The server reads them only
from the user-level `config.json`, which `soase-validator config show` locates.
The `soase-validator config` command has no subcommand that writes aliases, so
add the `aliases` object to that file yourself.

### Extension Settings

These control the extension and are never sent to the server:

- `soase-validator.uvPath`: path to `uvx` or `uvx.exe` itself. Default: empty.
- `soase-validator.serverSource`: package source passed to `uvx --from`.
  Default: empty, which means the default source (see
  [Network access](#network-access-and-offline-use)).
- `soase-validator.startupTimeoutSeconds`: seconds to wait for the server to
  answer `initialize`. Default 180, minimum 10. The first start can take long
  while `uvx` downloads packages.
- `soase-validator.trace.server`: `off`, `messages` or `verbose`. Default
  `off`. `messages` logs the method name and request id of each protocol
  message. `verbose` also logs parameters, which can include mod file content.

### Example

```json
{
  "soase-validator.gameVersion": "rebellion-1.98",
  "soase-validator.referenceRoots": {
    "rebellion-1.98": "~/path/to/sins-rebellion-reference"
  },
  "soase-validator.modRoots": ["~/path/to/my-mod"]
}
```

## Commands

All commands are available from the command palette.

- **SoaSE Validator: Restart Server** stops the server, finds `uvx` again,
  starts a new server and sends the settings again. It also starts a server
  that you stopped with **Stop Server**, and clears the automatic restart
  count.
- **SoaSE Validator: Stop Server** stops the server and sets the status to
  `stopped`. The server is not started again on document events until you run
  **Restart Server**.
- **SoaSE Validator: Show Output** reveals the `SoaSE Validator` output
  channel.
- **SoaSE Validator: Show Status** shows the state, the resolved `uvx` path, the
  server command and the server version. Missing values show as `not
  available`; a running server that reports no version shows `unknown`.

## States

The status bar item reads `SoaSE: <state>` and is visible while a SoaSE file is
the active editor. Select it to run **Show Status**.

- `stopped`: no server is running. This is the state before the first start and
  after **Stop Server**.
- `starting`: the server process was launched and has not yet answered
  `initialize`.
- `running`: the server answered `initialize`.
- `error`: the server could not be started or has failed. The cause is in the
  output channel.

If the server exits unexpectedly while running, the extension restarts it
automatically, up to three times within five minutes. After a fourth exit in
that window it stops and sets the state to `error`; run **Restart Server** to
try again.

## Network access and offline use

The extension makes no network requests of its own, has no telemetry and never
sends mod content, file paths or settings anywhere. The only network access is
the `uvx` fetch of the server package when `uvx` runs the server command:

```
uvx --from <source> soase-validator-lsp
```

`<source>` defaults to `git+https://github.com/Donos47/soase-validator`, which
follows the default branch of the repository. No tag or commit is pinned.

To avoid the fetch, point `soase-validator.serverSource` at a local checkout of
the repository, for example `~/path/to/soase-validator`. `uvx` then builds the
server from that directory and needs no network beyond what that source
requires. A source that `uvx` already has available also starts without a
connection. If `uvx` cannot fetch the package, the extension reports a start
failure and does not retry on its own.

## Troubleshooting

- Open the `SoaSE Validator` output channel with **SoaSE Validator: Show
  Output**. It holds the extension's timestamped messages and the server's
  standard error, including the exit code and the last 20 lines after an
  unexpected exit.
- Run **SoaSE Validator: Show Status** to see the state, the `uvx` path that was
  found and the exact server command.
- A slow first start is normal while `uvx` downloads and builds the package.
  Raise `soase-validator.startupTimeoutSeconds` if it times out.
- If `uvx` exits before the server answers, the notification shows the first 20
  lines of its output and the output channel has all of it. The extension does
  not retry; fix the cause and run **Restart Server**.
- Set `soase-validator.trace.server` to `messages` to see the protocol traffic.

## Building from source

Use this when you want a build of the current source. You need Node.js 24 or newer,
npm and a clone of this repository. From the `vscode-extension/` directory:

```
npm ci
npm run package
```

`npm run package` compiles, lints, checks the package contents and writes
`dist/soase-validator-<version>.vsix`. It exits with a non-zero code and leaves
no partial file when a step fails. Install the file as described in
[Installing the .vsix](#installing-the-vsix).

The individual steps, which you can also run on their own:

```
npm run compile
npm run lint
npm run test
```

- `npm run compile` builds the TypeScript sources into `out/`.
- `npm run lint` runs ESLint.
- `npm run test` compiles, then runs the unit and property tests and the VS Code
  host tests.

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
## Credits

This extension builds on the work of others.

- ZombiesRus5 wrote the Eclipse SoaSE plugin. Its Definitions and validation
  behaviour are what the `soase-validator` Engine reproduces.
- GoaFan77 wrote the Sins manifest updater script, whose behaviour is
  incorporated in the Engine's manifest sync.
- Stardock Entertainment and Ironclad Games created Sins of a Solar Empire.
  The file formats, names and rules the tool checks belong to the game. No game
  content is included here.

This is an unofficial community tool. It is not affiliated with or endorsed by
Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77.

## License

Released under the MIT License (see `LICENSE`). That license does not cover the
third-party works credited above. See the
[main README](../README.md#license) for details.
