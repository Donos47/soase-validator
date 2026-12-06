# SoaSE Validator for VS Code

A VS Code extension for Sins of a Solar Empire (Sins 1) mod files. It starts the
[soase-validator](../README.md) language server and connects it to the editor,
so you get diagnostics, completion, hover help, go-to-definition, syntax
coloring and a quick fix that adds a file missing from its manifest.

All validation and configuration logic lives in the `soase-validator` Engine
behind the language server. The extension registers the file types, finds
`uvx`, starts the server over stdio, forwards editor settings and offers
commands to restart and inspect the server.

The extension runs on Windows, macOS and Linux and never transmits mod content.
It is an unofficial community tool, not affiliated with or endorsed by
Stardock Entertainment, Ironclad Games, ZombiesRus5 or GoaFan77. See
[Credits](#credits).

The extension is not published on the Visual Studio Marketplace or Open VSX. To
give an AI agent access to the validator through MCP, see the
[main README](../README.md#mcp-server).

## Installation

The extension needs VS Code 1.131.0 or later. Kiro 1.4.121 and later meet the minimum, so the same `.vsix` installs in
Kiro. It also needs [uv](#prerequisites) to run the server; syntax coloring works
without it.

### Prerequisites

The extension runs the server with `uvx`, which is part of
[uv](https://docs.astral.sh/uv/). Follow the
[uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/).
The extension never installs `uv` itself.

`uv` must be able to provide Python 3.14 or later; `uvx` downloads a managed
Python when none is available, so managed Python downloads must stay enabled in
the `uv` configuration. No minimum `uv` version is required.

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

### Installing the .vsix

1. Download `soase-validator-<version>.vsix` from the latest
   [GitHub release](https://github.com/Donos47/soase-validator/releases), or
   build it yourself (see [Building from source](#building-from-source)).
2. Open the Extensions view.
3. Choose the `...` menu at the top of the view and select **Install from
   VSIX...**.
4. Pick the `.vsix` file. Reload the window if the editor asks you to.

In VS Code you can also install from a terminal:

```
code --install-extension <file>.vsix
```

To update, install the newer `.vsix` the same way.

### Building from source

You need Node.js 24 or newer, npm and a clone of this repository. From the
`vscode-extension/` directory:

```
npm ci
npm run package
```

`npm run package` compiles, lints, checks the package contents and writes
`dist/soase-validator-<version>.vsix`. It exits with a non-zero code and leaves
no partial file when a step fails. Install the file as described in
[Installing the .vsix](#installing-the-vsix).

The individual steps:

- `npm run compile` builds the TypeScript sources into `out/`.
- `npm run lint` runs ESLint.
- `npm run test` compiles, then runs the unit and property tests and the VS Code
  host tests.

## Configuration

The extension works without configuration for a project that has a `soase.json`.
Otherwise set the Server Settings below, or create a `soase.json` with
`soase-validator init` (see the
[main README](../README.md#configuration)). Every setting id starts with
`soase-validator.`.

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

### Server Settings

These are forwarded to the server, using the `soase.json` key names. For what
each means, see the [main README](../README.md#settings).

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

Research cost settings (`research.tiers`) and Layer aliases (`aliases`) are not
editor settings. Set `research.tiers` in `soase.json` (see
[Research costs](../README.md#research-costs)) and add `aliases` to the
user-level `config.json`, which `soase-validator config show` locates.

The extension sends only the settings you have set, leaves paths unchanged and
does not read `soase.json` or the user-level file. A setting with the wrong type
is left out and reported once in the output channel. The nearest project
`soase.json` and the server's environment variables take precedence over editor
settings; the full order is in
[Where settings come from](../README.md#where-settings-come-from).

Changing a Server Setting reaches the running server without a restart. Editing
`soase.json` or the user-level file needs no action either, because the server
watches those files.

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

## Usage

### Supported files

The extension registers the language `soase` for these file extensions:
`.entity`, `.galaxy`, `.brushes`, `.sounddata`, `.str`, `.constants`,
`.galaxyScenarioDef`, `.particle`, `.explosiondata`, `.window`,
`.playerThemes`, `.manifest` and `.mesh`.

It activates when you open one of these files, or open a folder that contains a
`soase.json` or a file of one of the types from `.entity` through
`.explosiondata`. In an untrusted workspace the server is not started, because
the server command and the settings name executables and file paths. It starts
once you trust the workspace, without a window reload.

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
  available from the command line as `soase-validator validate` and
  `soase-validator manifest sync`.
- Hovering any value that names a file, in entity files and in `.window`,
  `.playerThemes`, `.galaxy`, `.galaxyScenarioDef`, `.constants`,
  `.starscapedata`, `.particle` and `.sounddata` files, shows the file that
  provides it. The file name in a reference or manifest popup is a link to the
  file in the providing Layer and opens the same file as go-to-definition.
- `.mesh` files are colored when the file is text. VS Code does not open binary
  meshes as text, so they are never colored or validated.

### Syntax coloring

A TextMate grammar colors the supported files by token shape: key, string,
number, hex color, boolean, list punctuation (`[` and `]`) and the `=` operator.
The active theme chooses the colors. The grammar reads one line at a time and
does not know which key a value belongs to, so it never judges whether a value
is valid; the server reports that as diagnostics.

Coloring works without the server: in an untrusted workspace, before the server
has started and when `uvx` is not found. Booleans are colored in any
capitalization, but the server accepts only lowercase.

### Commands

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

### States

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
follows the default branch of the repository.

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

## Changelog

See [CHANGELOG.md](../CHANGELOG.md).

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
