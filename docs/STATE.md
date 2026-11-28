# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
Done for the first run means: at least three main libraries accepted in all arms, benchmark jobs recorded, results tables computed by script, and a draft write-up held for Daniel.

## Run clock
Run start: Sat Nov 28 12:37:40 UTC 2026.
Wall clock cap: 12 hours after the start time, so Sun Nov 29 00:37:40 UTC 2026.
Stopped once at 13:50 UTC by the disk kill rule; restarted at 14:03 UTC with 19 GB free.
Timing runs on this laptop (fallback): the GitHub Actions account has no credits (Daniel, 2026-11-28).
Daniel is not in the loop. Do not wait for him.

## Accepted by the referee
No arm yet. Milestone M1 is done: `referee-v1` at `97231c2` is locked in `oracle.lock`; identity passes; 28 of 28 cheats rejected; mutants 47 of 50 (`docs/strength/mdurl.md`).

## In progress (milestone M2, pilot `mdurl`)
- Implementers started 14:12 UTC, 60 minute boxes, attempt 1: `impl-mdurl-py-opt-1` and `impl-mdurl-rust-1`, each in its own worktree. Their briefs are `prompts/worker.md` filled with `prompts/filled/mdurl-*.md`.
- Helper `oracle-sortedcontainers` writes `oracle/sortedcontainers/` in the referee repository (uncommitted until checked).
- `oracle/docstring-parser/` is verified and in `referee-v1`. `oracle/h11/` is verified at referee commit `6e5434f` (identity with timing passes, mutants 46 of 50, survivors equivalent); it needs the tag `referee-v2` before `h11` arms start.

## Next
1. When an implementer reports: `scripts/referee.sh mdurl <arm> <commit>`. Pass: squash to `main` with trailers, tag `accepted/mdurl-<arm>`, attempt row, push. Fail: attempt row, fresh implementer with the minimized divergence.
2. After `mdurl-rust` is accepted: `mdurl-py-twin` (30 minute box, brief points at the accepted rust code).
3. Benchmark on the laptop: copy the accepted arms and `original` to a scratch folder with `SOURCE.json`, run `python3 referee/__main__.py bench --library mdurl --arms-dir DIR --out bench/manifests/mdurl/laptop-N --environment laptop-fallback` three times from the tag clone, with no implementer running. Then `python3 scripts/analyze.py`.
4. Check the `sortedcontainers` oracle when its helper reports, commit it, tag `referee-v2`, write `docs/strength/h11.md`, and update `oracle.lock` only when no `mdurl` verdict is pending. Then M2 research gate and retro, then `h11` arms.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
