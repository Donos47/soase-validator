import * as fs from 'node:fs';
import * as path from 'node:path';
import * as vsctm from 'vscode-textmate';
import * as oniguruma from 'vscode-oniguruma';

/** Grammar entry of the `soase` language in `package.json`. */
export interface GrammarContribution {
  readonly language: string;
  readonly scopeName: string;
  readonly path: string;
}

/** Root of the extension package, resolved from `out/test/support/`. */
export const PACKAGE_ROOT = path.resolve(__dirname, '..', '..', '..');

let grammarPromise: Promise<vsctm.IGrammar> | undefined;
let wasmPromise: Promise<void> | undefined;

/**
 * Reads `package.json` and returns the grammars contribution for `soase`.
 *
 * @returns The contribution entry.
 * @throws Error when the manifest has no grammar for the `soase` language.
 */
export function readGrammarContribution(): GrammarContribution {
  const manifest = JSON.parse(
    fs.readFileSync(path.join(PACKAGE_ROOT, 'package.json'), 'utf8'),
  ) as { contributes: { grammars: GrammarContribution[] } };
  const entry = manifest.contributes.grammars.find((grammar) => grammar.language === 'soase');
  if (entry === undefined) {
    throw new Error('package.json contributes no grammar for the soase language');
  }
  return entry;
}

/**
 * Loads the Grammar named by the manifest, once per process.
 *
 * @returns The compiled Grammar.
 * @throws Error when the grammar file cannot be read or parsed.
 */
export function loadGrammar(): Promise<vsctm.IGrammar> {
  if (grammarPromise === undefined) {
    grammarPromise = createGrammar();
  }
  return grammarPromise;
}

async function createGrammar(): Promise<vsctm.IGrammar> {
  if (wasmPromise === undefined) {
    const wasm = fs.readFileSync(require.resolve('vscode-oniguruma/release/onig.wasm'));
    wasmPromise = oniguruma.loadWASM(wasm);
  }
  await wasmPromise;
  const contribution = readGrammarContribution();
  const registry = new vsctm.Registry({
    onigLib: Promise.resolve({
      createOnigScanner: (patterns: string[]) => new oniguruma.OnigScanner(patterns),
      createOnigString: (text: string) => new oniguruma.OnigString(text),
    }),
    loadGrammar: (scopeName: string) => {
      if (scopeName !== contribution.scopeName) {
        return Promise.resolve(null);
      }
      const file = path.join(PACKAGE_ROOT, contribution.path);
      return Promise.resolve(vsctm.parseRawGrammar(fs.readFileSync(file, 'utf8'), file));
    },
  });
  const grammar = await registry.loadGrammar(contribution.scopeName);
  if (grammar === null) {
    throw new Error(`Grammar ${contribution.scopeName} did not load`);
  }
  return grammar;
}

/**
 * Tokenizes one Line from the initial state.
 *
 * @param grammar The loaded Grammar.
 * @param line The Line text without a line terminator.
 * @returns The leaf scope of every UTF-16 code unit, or undefined where only the root scope applies.
 */
export function scopesOf(grammar: vsctm.IGrammar, line: string): (string | undefined)[] {
  const result: (string | undefined)[] = new Array<string | undefined>(line.length).fill(
    undefined,
  );
  const tokens = grammar.tokenizeLine(line, vsctm.INITIAL).tokens;
  for (const token of tokens) {
    const scope = token.scopes.length > 1 ? token.scopes[token.scopes.length - 1] : undefined;
    for (let i = token.startIndex; i < Math.min(token.endIndex, line.length); i += 1) {
      result[i] = scope;
    }
  }
  return result;
}
