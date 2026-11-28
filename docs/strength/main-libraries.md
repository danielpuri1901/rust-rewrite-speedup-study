# Oracle strength: main libraries

Written 2026-11-28 by the orchestrator. Referee tag: `referee-v4`.
Each oracle was written by a helper agent that never builds an arm of that library.
The orchestrator ran the identity verdict for every library itself.
It ran the mutants itself for `h11` (`runs/strength/h11-mutants.json`); for the other four the mutant numbers come from the helper's report and can be reproduced with the `mutants` command of the referee.

| library | upstream tests | fuzz cases per full run | mutants caught | by tests alone | by fuzz alone | survivors |
|---|---|---|---|---|---|---|
| `h11` | 78 | 12,000 | 46 of 50 | 40 | 45 | 4, all equivalent |
| `docstring-parser` | 254 | 18,000 | 47 of 50 | 44 | 47 | 3, all equivalent |
| `sortedcontainers` | 297 | 4,800 | 49 of 50 | 45 | 49 | 1, equivalent |
| `hyperframe` | 109 | 12,000 | 50 of 50 | 48 | 50 | none |
| `jmespath` | 992 | 9,000 | 50 of 50 | 46 | 50 | none |

## Survivors and why they are equivalent

- `h11`: a default value in an `@overload` stub, which never runs; a search start offset in the receive buffer that an earlier check makes harmless; `init=False` on a dataclass that defines its own `__init__`; an explicit `return None` at the end of a branch.
- `docstring-parser`: `len(value) > 0` against `>= 0` where the regex gives the same result on an empty string; an index inside a block that cannot run, because `returns` set implies `many_returns` is not empty; a slice whose truth value does not change.
- `sortedcontainers`: `stop > _len` against `>=` in `SortedKeyList.index`, where the branch assigns `stop = _len` and changes nothing when they are equal.

## What the mutants changed the generators

- `h11`: a mutant on an event class line showed that nothing tried to change an event, so the fuzz now sets and deletes event attributes.
- `jmespath`: one mutant in the comparison of numbers 0 and 1 with booleans passed the first fuzz; cases for that comparison were added.
- `hyperframe`: a run over all 344 mutation sites left 4 survivors; 3 are equivalent and the fourth (the `stacklevel` of a warning) led to recording the warning's line number.

## Limits

- Parity covers declared, exact argument types; see the decision of 2026-11-28 and `docs/HELD.md`.
- The `sortedcontainers` oracle records the internal layout (sublist lengths, the index, the load), because the upstream tests already require it. A port must keep the same split and merge policy.
- The `rust` arm of every main library may be a hybrid with at most 50% of the original's statement lines in Python.
