# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
Done for the first run means: at least three main libraries accepted in all arms, benchmark jobs recorded, results tables computed by script, and a draft write-up held for Daniel.

## Run clock
Run start: Sat Nov 28 12:37:40 UTC 2026.
Wall clock cap: 12 hours after the start time, so Sun Nov 29 00:37:40 UTC 2026.
Daniel is not in the loop. Do not wait for him.

## Accepted by the referee
Nothing yet. No arm has run.

## In progress (milestone M1)
- Done: toolchain, `docs/selection.md`, remotes, referee runner and `mdurl` oracle (untagged, pushed to `main` of the referee repository), M1 research gate (novelty holds).
- Identity run for `mdurl`: pass, 188 tests, 0 divergences. Mutants: 47 of 50 caught, the 3 survivors are unreachable code.
- Running as subagents: the red team writes the cheat suite in `../rust-rewrite-referee/cheats/mdurl/`; helpers write `oracle/h11/` and `oracle/docstring-parser/` there. Their files are uncommitted until the orchestrator checks them.
- Selection: pilot `mdurl`; main libraries in order `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`, `jmespath`. All six originals are vendored under `cases/`.

## Next
1. Run `python3 referee/__main__.py cheats --library mdurl ...` in the referee repository. Every cheat must fail. Fix the referee for any cheat that passes.
2. Commit the cheats, tag `referee-v1`, push, write `oracle.lock` (`tag:`, `commit:`, `remote:` lines), write `docs/strength/mdurl.md`, mark M1 tasks done.
3. Start `mdurl-py-opt` and `mdurl-rust` implementers (60 minute boxes) with the briefs from `prompts/worker.md`; then `mdurl-py-twin`; then the benchmark branch `bench/mdurl` in the referee repository and the workflow run.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- `oracle.lock` does not exist yet, so `scripts/referee.sh` and `scripts/fast-check.sh` cannot run.
- The `bench` command and the GitHub Actions workflow in the referee repository are untested on Linux.
- The in-package test mode of the referee (needed for `h11`) is untested.
