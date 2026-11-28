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
- `mdurl-rust`: pass `25981d44908e`, attempt 1, 35 minutes, tag `accepted/mdurl-rust` (188 tests, 18,000 fuzz cases, 0 hard, 130 soft).
- `mdurl-py-opt`: pass `f4ada327b903`, attempt 1, 37 minutes, tag `accepted/mdurl-py-opt` (0 hard, 0 soft).
Verdict files are in `runs/verdicts/`. Referee: `referee-v1` at `97231c2`, locked in `oracle.lock`.

## In progress (milestone M2, pilot `mdurl`)
- `impl-mdurl-py-twin-1` started 14:52 UTC, 30 minute box, attempt 1. Its brief is `prompts/worker.md` with the py-twin rules (follow `cases/mdurl/rust/src/lib.rs` function by function, write `NOTES.md`).
- M2 research gate: done, novelty narrowed; see the newest entry in `docs/DECISIONS.md` (claim wording, merge order for sibling arms, ranges for three repeats).
- `redteam-mdurl-sweep` hunts divergences in the accepted arms and writes findings to `runs/redteam/mdurl/`.
- Helper `oracle-hyperframe` writes `oracle/hyperframe/` in the referee repository (uncommitted until checked).
- Referee repository `main` is at `8fde70a`, past the tag: verified oracles for `h11` (46 of 50 mutants) and `sortedcontainers` (49 of 50). `docstring-parser` is in the tag (47 of 50). `jmespath` has no oracle yet.

## Next
1. When `py-twin` reports: `scripts/referee.sh mdurl py-twin <commit>`, then accept or retry as for the other arms.
2. Benchmark on the laptop with no implementer running: copy `original`, `py-opt`, `rust`, `py-twin` from `main` to a scratch folder with `SOURCE.json`, then three runs of `python3 ~/.cache/rust-rewrite-study/referee/referee-v1/referee/__main__.py bench --library mdurl --arms-dir DIR --out bench/manifests/mdurl/laptop-N --fast --environment laptop-fallback`. Then `python3 scripts/analyze.py`.
3. Close M2: read the research reports and the red-team findings, write the retro in `docs/LEDGER.md`, add rule lines to `AGENTS.md`. If the loop changed, rerun the pilot arms.
4. M3: commit the `hyperframe` oracle, tag `referee-v2`, update `oracle.lock`, write `docs/strength/<library>.md` for `h11`, `docstring-parser`, `sortedcontainers`. Start `h11-py-opt` and `h11-rust`. Keep two implementer slots busy; run all main-library benchmarks when no implementer runs.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
