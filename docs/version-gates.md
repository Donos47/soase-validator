# Version gates

Definitions mark fields, structures, enumerations and enumeration members with a `version` attribute. This page documents how soase-validator reads that attribute and how far the reading is verified.

Only Rebellion 1.98 is audited. Every other Game Version is unaudited and best-effort, and follows the original ZombiesRus5 plugin's definitions. The `versions` command and the MCP `versions` tool list the unverified tokens.

## Reading a gate

A gate is a list of tokens separated by commas or spaces. The element is defined for a Game Version when any one token is satisfied. A missing or empty gate is defined for every version.

## Capability sets

Each Game Version satisfies a fixed set of tokens.

| Game Version | Tokens satisfied |
| --- | --- |
| Vanilla | `Vanilla`, `NotRebellion`, `NotDiplomacyOrRebellion` |
| Entrenchment | `Entrenchment`, `EntrenchmentOnly`, `NotRebellion`, `NotDiplomacyOrRebellion` |
| Diplomacy | `Entrenchment`, `Diplomacy`, `DiplomacyOnly`, `NotRebellion` |
| Rebellion 185 | `Entrenchment`, `Diplomacy`, `Rebellion`, `Rebellion185` |
| Rebellion 193 | the 185 tokens and `Rebellion193` |
| Rebellion 194 | the 193 tokens and `Rebellion194` |
| Rebellion 1.98 | the same tokens as Rebellion 194 |

A bare "Rebellion" means Rebellion 1.98.

A file's `SinsArchiveVersion` selects the capability set used for it: the level itself when it is older than the project, and the project's version otherwise. A file with a `TXT` header has no `SinsArchiveVersion` and uses the Rebellion 185 set when the project is newer than 185; `.galaxy` files are the exception and keep the project's version, because `TXT` galaxy files of the Rebellion 1.98 Reference Root hold keys of newer sets. A project at or below Rebellion 185 keeps its own version for every `TXT` file. A `TXT2` file without a usable `SinsArchiveVersion` uses the project's version. A file labelled 194 in a Rebellion 1.98 project uses the Rebellion 1.98 set.

## Verification against Rebellion 1.98

Each token was checked by changing the Rebellion 1.98 capability set by one token and validating every file of the Rebellion 1.98 Reference Root again. A token the set satisfies is verified when removing it makes real files fail. A token the set does not satisfy is verified when adding it makes real files fail. A token whose change leaves the result unchanged is marked unverified, because no real file separates the two readings.

| Token | In the 1.98 set | Status | Evidence |
| --- | --- | --- | --- |
| `Vanilla` | no | verified | Adding it makes files fail the key-order check of the planet module structures. |
| `Entrenchment` | yes | verified | Removing it makes files fail on unknown keys and values. |
| `Diplomacy` | yes | verified | Removing it makes files fail on unknown keys and values. |
| `DiplomacyOnly` | no | verified | Adding it makes the player entity files fail on unknown keys inside `raceRelationsModifier`. |
| `Rebellion` | yes | verified | Removing it makes most files fail. |
| `Rebellion193` | yes | verified | Removing it makes files fail on unknown keys, including the files labelled 193. |
| `Rebellion185` | yes | unverified | Removing it changes no result. The fields it gates are either absent from the data or have a `Rebellion193` variant that applies. The Reference Root holds no file labelled 185. |
| `Rebellion194` | yes | unverified | No Definition carries this token, so no file can exercise it. |
| `EntrenchmentOnly` | no | unverified | Adding it changes no result. No real file uses a key it gates. |
| `NotRebellion` | no | unverified | Adding it changes no result. No real file uses a key it gates. |
| `NotDiplomacyOrRebellion` | no | unverified | Adding it changes no result. No real file uses a key it gates. |

The plugin's version selection agrees with the reading of the three unverified exclusion tokens: selecting Rebellion in the plugin rejects `EntrenchmentOnly`, `NotRebellion` and `NotDiplomacyOrRebellion`. The plugin is a cross-check only, so these stay marked unverified.

## Rules beyond gate level 194

Rebellion 1.98 needs no rules beyond gate level 194. Validating the Reference Root as a Rebellion 194 project and as a Rebellion 1.98 project gives the same Diagnostics, and the Rebellion 1.98 audit needs no token added or removed. `versions.json` therefore carries no `overrides` entry. A later audit that finds data needing one records it there with its evidence.

## Where the data lives

`src/soase_validator/definitions/versions.json` holds the audit status per Game Version, the `overrides` (add or remove tokens per version), the `unverified` token list and a short `evidence` note per token.
