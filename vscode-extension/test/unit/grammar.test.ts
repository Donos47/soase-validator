import * as assert from 'node:assert';
import type { IGrammar } from 'vscode-textmate';
import { loadGrammar, scopesOf } from '../support/grammar-loader';

const KEY = 'support.type.property-name.soase';
const STRING = 'string.quoted.double.soase';
const NUMBER = 'constant.numeric.soase';
const HEX = 'constant.other.color.soase';
const PUNCT = 'punctuation.definition.list.soase';

/** Expected scope of one substring of a Line; `undefined` means no Scope Name. */
type Expectation = readonly [text: string, scope: string | undefined];

/**
 * Asserts the scope of every character of each expected substring, in order.
 *
 * @param grammar The loaded Grammar.
 * @param line The Line to tokenize.
 * @param expected Substrings, searched left to right, with their expected scope.
 * @throws AssertionError naming the Line, the substring and the first differing character.
 */
function expectScopes(grammar: IGrammar, line: string, expected: readonly Expectation[]): void {
  const scopes = scopesOf(grammar, line);
  let cursor = 0;
  for (const [text, scope] of expected) {
    const start = line.indexOf(text, cursor);
    assert.notStrictEqual(start, -1, `${JSON.stringify(text)} not found in ${JSON.stringify(line)}`);
    for (let i = start; i < start + text.length; i += 1) {
      assert.strictEqual(
        scopes[i],
        scope,
        `line ${JSON.stringify(line)}, text ${JSON.stringify(text)}, char ${JSON.stringify(
          line[i],
        )} at ${i}: expected ${String(scope)}, actual ${String(scopes[i])}`,
      );
    }
    cursor = start + text.length;
  }
}

describe('Grammar, shapes of .window, .playerThemes, .manifest and text .mesh', () => {
  let grammar: IGrammar;

  before(async () => {
    grammar = await loadGrammar();
  });

  describe('.window', () => {
    it('colors a list with a space before a comma', () => {
      expectScopes(grammar, '\t\tarea [0, 62 , 250, 30]', [
        ['area', KEY],
        ['[', PUNCT],
        ['0', NUMBER],
        [',', PUNCT],
        ['62', NUMBER],
        [',', PUNCT],
        ['250', NUMBER],
        [',', PUNCT],
        ['30', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors a list without spaces', () => {
      expectScopes(grammar, '\t\tsize [1,951]', [
        ['size', KEY],
        ['[', PUNCT],
        ['1', NUMBER],
        [',', PUNCT],
        ['951', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors an eight-digit hex colour and a shorter hex colour', () => {
      expectScopes(grammar, '\tactiveHumanColor ffa0b0c0', [
        ['activeHumanColor', KEY],
        ['ffa0b0c0', HEX],
      ]);
      expectScopes(grammar, '\tbarColor0 ff80', [
        ['barColor0', KEY],
        ['ff80', HEX],
      ]);
    });

    it('colors values that carry trailing tabs', () => {
      expectScopes(grammar, '\ticon "brush-name"\t', [
        ['icon', KEY],
        ['"brush-name"', STRING],
        ['\t', undefined],
      ]);
      expectScopes(grammar, '\titemGap 4\t', [
        ['itemGap', KEY],
        ['4', NUMBER],
      ]);
      expectScopes(grammar, '\tisBackdropStretched TRUE\t', [
        ['isBackdropStretched', KEY],
        ['TRUE', 'constant.language.boolean.soase'],
      ]);
      expectScopes(grammar, '\tbuttonInternals\t', [['buttonInternals', KEY]]);
    });

    it('colors a line indented with a space before tabs', () => {
      expectScopes(grammar, ' \t\tarea [1,2,3,4]', [
        ['area', KEY],
        ['[', PUNCT],
        ['1', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors an empty string and a hyphenated key', () => {
      expectScopes(grammar, '\tlabelText-SavedSinglePlayer ""', [
        ['labelText-SavedSinglePlayer', KEY],
        ['""', STRING],
      ]);
    });

    it('colors the TXT2 header as a Key', () => {
      expectScopes(grammar, 'TXT2', [['TXT2', KEY]]);
    });

    it('colors a header line that starts with a UTF-8 BOM', () => {
      expectScopes(grammar, '\uFEFFTXT', [['TXT', KEY]]);
    });
  });

  describe('.playerThemes', () => {
    it('colors the count, the string and the 2-integer list', () => {
      expectScopes(grammar, 'themeCount 16', [
        ['themeCount', KEY],
        ['16', NUMBER],
      ]);
      expectScopes(grammar, '\ttextureName "ui/theme-icons"', [
        ['textureName', KEY],
        ['"ui/theme-icons"', STRING],
      ]);
      expectScopes(grammar, '\tstartTopLeft [0, 64]', [
        ['startTopLeft', KEY],
        ['[', PUNCT],
        ['0', NUMBER],
        ['64', NUMBER],
        [']', PUNCT],
      ]);
      expectScopes(grammar, 'Icon', [['Icon', KEY]]);
    });
  });

  describe('.manifest', () => {
    it('colors the header, the count line and the name line', () => {
      expectScopes(grammar, 'TXT', [['TXT', KEY]]);
      expectScopes(grammar, 'entityNameCount 12', [
        ['entityNameCount', KEY],
        ['12', NUMBER],
      ]);
      expectScopes(grammar, 'entityName "sample-ship.entity"', [
        ['entityName', KEY],
        ['"sample-ship.entity"', STRING],
      ]);
    });
  });

  describe('text .mesh', () => {
    it('colors a whitespace list with padding', () => {
      expectScopes(grammar, 'MaxBoundingExtents [ 1.5 -2 0.25 ]', [
        ['MaxBoundingExtents', KEY],
        ['[', PUNCT],
        ['1.5', NUMBER],
        ['-2', NUMBER],
        ['0.25', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors a keyless row with a leading space', () => {
      expectScopes(grammar, ' [ 0.5 -0.25 1 ]', [
        ['[', PUNCT],
        ['0.5', NUMBER],
        ['-0.25', NUMBER],
        ['1', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors a key that contains a colon', () => {
      expectScopes(grammar, 'NumCachedVertexIndicesInDirection:UP 12', [
        ['NumCachedVertexIndicesInDirection:UP', KEY],
        ['12', NUMBER],
      ]);
    });

    it('colors an Orientation header and its keyless rows', () => {
      expectScopes(grammar, 'Orientation', [['Orientation', KEY]]);
      expectScopes(grammar, '\t[ 1 0 0 ]', [
        ['[', PUNCT],
        ['1', NUMBER],
        ['0', NUMBER],
        ['0', NUMBER],
        [']', PUNCT],
      ]);
    });

    it('colors a boolean and a decimal value', () => {
      expectScopes(grammar, 'hasValidTangents TRUE', [
        ['hasValidTangents', KEY],
        ['TRUE', 'constant.language.boolean.soase'],
      ]);
      expectScopes(grammar, 'BoundingRadius 12.5', [
        ['BoundingRadius', KEY],
        ['12.5', NUMBER],
      ]);
    });
  });
});
