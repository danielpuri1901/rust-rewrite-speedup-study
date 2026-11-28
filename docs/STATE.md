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
- `mdurl-rust`: pass `25981d44908e`, attempt 1, 35 minutes (0 hard, 130 soft).
- `mdurl-py-opt`: pass `f4ada327b903`, attempt 1, 37 minutes (0 hard, 0 soft).
- `mdurl-py-twin`: pass `33422be04367`, attempt 1, 10 minutes (0 hard, 120 soft).
All three are on `main` with tags `accepted/mdurl-<arm>`; verdict files are in `runs/verdicts/`. They were judged under `referee-v1`.
Referee now: `referee-v3` at the commit in `oracle.lock` (oracles for `mdurl`, `h11`, `docstring-parser`, `sortedcontainers`; hybrid rust rule for the three main libraries).

## In progress
- M2 is closed except for the official pilot benchmark: research gate done (novelty narrowed), red-team sweep done (findings in `docs/HELD.md`), retro written in `docs/LEDGER.md`. No rerun of the pilot.
- M3: `impl-h11-py-opt-1` and `impl-h11-rust-1` started 15:04 UTC, 60 minute boxes, attempt 1. The rust brief allows a hybrid with at most 411 statement lines in Python.
- The benchmark smoke run for `mdurl` passed (6 arms, 9 benchmarks, 0 problems, 7 minutes, under load, not a result). Staged arms: `$TMPDIR/bench-arms-mdurl` with `SOURCE.json`; restage from `main` if the folder is gone.
- The `hyperframe` oracle is verified at referee commit `40aa2dc`, after the tag. The `jmespath` oracle is verified (50 of 50 mutants). The tag `referee-v4` holds all six oracles; `oracle.lock` still points at `referee-v3` and moves to `referee-v4` as soon as the two `h11` verdicts are done (the `h11` oracle files are the same in both tags).
- Public workload samples exist for `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`.

## Next
1. When an `h11` arm reports: `scripts/referee.sh h11 <arm> <commit>`. Keep an accepted arm on its branch until the sibling arm is accepted or blocked (merge order rule), then squash both, tag, attempt rows. Then `h11-py-twin` (30 minutes).
2. Keep two implementer slots busy: next library is `docstring-parser` (oracle in the tag; write `cases/docstring-parser/workloads-sample.py` like the `h11` one), then `sortedcontainers`, `hyperframe`, `jmespath`.
3. Benchmarks need a quiet laptop. Run them in a block when no implementer runs, at the latest from 21:30 UTC: for each library with accepted arms, three runs of `python3 ~/.cache/rust-rewrite-study/referee/<tag>/referee/__main__.py bench --library L --arms-dir DIR --out bench/manifests/L/laptop-N --fast --environment laptop-fallback`, 60 seconds apart. Then `python3 scripts/analyze.py`.
4. M3 research gate, then M4: results tables, `docs/writeup/`, `docs/HELD.md`. Write `docs/strength/<library>.md` for each main library from `runs/strength/`.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
