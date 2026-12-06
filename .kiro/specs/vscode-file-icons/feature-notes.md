# VS Code file type icons: feature notes

Status: the shared icon (see "Shared icon" below) shipped in 0.3.5 and is confirmed working with VSCode Great Icons. Per-type icons remain an idea; turn them into requirements, design and tasks before implementing.

## Goal

Show a distinct icon per Sins file type in the VS Code file explorer and editor tabs. All types currently show the generic text file icon.

## Background

- The Extension registers every type under one language id, `soase`. VS Code allows one icon per language, so per-type icons need one language id per type.
- Splitting the language ids touches the TextMate grammar scope mapping, the language client `documentSelector` and any `onLanguage` activation events.
- Icons come from `contributes.languages[].icon` (`light` and `dark` SVGs). VS Code uses them only when the active file icon theme has no icon for the language.
- VS Code docs ("Language default icons", file icon theme guide) say a language icon is shown when the theme has specific file icons (so not a minimal theme), the theme has no icon for that language, extension or file name, and the theme does not set `"showLanguageModeIcons": false`. It is always shown when the theme sets `"showLanguageModeIcons": true`.
- VSCode Great Icons (the maintainer's theme) has specific file icons and does not set `showLanguageModeIcons`, so the icons should show. Confirm in the editor.
- A bundled file icon theme (`contributes.iconThemes`) would work everywhere but replaces the user's theme for all files. Rejected.

## Draft icon set

Original flat SVGs, 16x16 viewBox, light and dark variants. No game art.

| Extension | Icon idea |
|---|---|
| `.entity` | Hexagon outline with a small center dot |
| `.galaxy` | Spiral of three arcs around a center dot |
| `.galaxyScenarioDef` | Galaxy spiral with a small pennant in the corner |
| `.brushes` | Diagonal paintbrush with a short stroke trail |
| `.sounddata` | Speaker cone with two sound-wave arcs |
| `.str` | Speech bubble with two text lines |
| `.constants` | "#" glyph inside a rounded square |
| `.particle` | Cluster of three or four dots of varying size with a spark |
| `.explosiondata` | Eight-point starburst |
| `.window` | Window frame with a title bar and one inner panel |
| `.playerThemes` | Half-filled two-tone circle |
| `.manifest` | Checklist with three ticked lines |
| `.mesh` | Wireframe cube |

## Open points

1. Color families: group related types (for example entity-like in blue, audio and strings in green, visuals in orange), or one color per type.
2. Decided: `.mesh` gets its own language id and icon. The icon applies to the file in the explorer even though binary files do not open in the text editor.
3. Image format: the docs and the VS Code issues (#140047, #141335) only show PNG examples. The contribution point takes a path with no stated format. SVG is likely fine because it is loaded as a CSS image, but this is unconfirmed. Test one SVG in the editor before drawing all of them, and fall back to PNG if it fails.
4. Versioning: a language split and new supported language ids is a minor bump under `tech.md` (0.3.5 to 0.4.0), with a rebuilt `.vsix`.

## Verification ideas

- Host test: every contributed language id has an `icon` whose files exist and are included in the `.vsix` (extend `scripts/check-vsix-contents.mjs`).
- Existing behavior unchanged: grammar coloring, diagnostics, completion and hover work for every extension after the split.
- Manual check in VS Code with the default theme and with Great Icons.

## Why one language per icon

A theme or language icon is matched per language id. A theme can map file extensions to icons, but an extension that is not itself a file icon theme cannot. The only per-extension route is a bundled icon theme (rejected above; VS Code issue #139477 asks for selective overriding and has no such feature). So per-type icons need one language id per type. The cost is mostly package.json boilerplate and a client selector change, not new logic.

Side effects to check: user settings keyed `[soase]` stop applying, and the language picker and status bar show the per-type names.

## What needs to change

1. `package.json` `contributes.languages`: replace the single `soase` entry with one entry per extension, each with its own `id`, `extensions`, `aliases` and `icon` (`light` and `dark`). Keep `configuration` shared.
2. `contributes.grammars`: one entry per language id, all pointing at the same grammar file and scope `source.soase`.
3. `activationEvents`: one `onLanguage:<id>` per id (currently only `onLanguage:soase`).
4. Language client: `src/client/client-factory.ts` selects `language: 'soase'`. It needs a selector entry per id. Also check `src/activation.ts` and `src/ui/status-item.ts`, which reference the language id.
5. Tests: `test/support/grammar-loader.ts` and `test/unit/grammar.test.ts` reference `source.soase` and the language. Add a test that every contributed language has existing light and dark icon files.
6. Icon files: add `icons/<type>-light.svg` and `icons/<type>-dark.svg`. `.vscodeignore` does not exclude `icons/`, so they ship. Extend `scripts/check-vsix-contents.mjs` to require them.
7. Version 0.3.5 to 0.4.0 in `package.json` and `package-lock.json`, rebuild with `npm run package`, update the extension README and changelog.
8. Open question for the design: the server decides rules by file extension, so check that it does not depend on the client language id.

## Precedents and theme checks

- Atlas (Halo script extension, ILoveAGoodCrisp/Atlas) registers eight language ids for the same `.hsc` extension and gives each an `icon` with `dark` and `light` paths to SVG files. This shows SVG is accepted and that many language ids with icons is an established pattern.
- Zomboid Scripting (KuroNeko87/zomboid-Scripting) registers one language and no icon. Other game extensions found (Paradox script tools, AGS, Divinity) show no language icons either.
- A theme's own file extension mapping beats the language icon (VS Code issue #243826 describes Seti claiming `.sss` this way). Seti and VSCode Great Icons were checked locally: neither maps any of the extensions listed above, so language icons are not overridden by those two themes. Other themes may.

## Shared icon (implemented in 0.3.5)

Keep the single `soase` language and add one `icon` (`light` and `dark`). It needs no language split, grammar or client changes. Only `package.json`, two SVGs, the VSIX content check and the version bump change. It does not tell file types apart. `images/file-icon.png` is a 64x64 downscale of the extension icon, used for both light and dark. PNG is confirmed to work.



