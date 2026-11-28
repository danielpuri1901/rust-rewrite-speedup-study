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

## Accepted by the referee (12 arms; main libraries complete: 3 of 5, the minimum for a result)
- `mdurl` (pilot, judged under `referee-v1`): `rust` `25981d44908e`, `py-opt` `f4ada327b903`, `py-twin` `33422be04367`. All first attempt.
- `h11` (main 1, complete): `rust` `2ed86fd652d6` (hybrid, 260 statement lines in Python) and `py-opt` `fe32d5199050` under `referee-v3`, `py-twin` `5423f14e5ae8` under `referee-v4`. All first attempt.
- `docstring-parser` (main 2, complete): `rust` `b131827afa15` (hybrid, 357 statement lines in Python), `py-opt` `cbcc9498c683`, `py-twin` `5bec019ae228`, all first attempt under `referee-v4`.
- `sortedcontainers` (main 3, complete): `rust` `94c7e5095983` (hybrid, 666 statement lines in Python), `py-opt` `47698477ac3a`, `py-twin` `76e8c5540e47`, all first attempt under `referee-v4`.
All are on `main` with tags `accepted/<library>-<arm>`; verdict files are in `runs/verdicts/`; rows in `runs/attempts.jsonl`.
Referee now: `referee-v4` in `oracle.lock`, verified oracles for all six libraries (`docs/strength/`).

## In progress (M3)
- `hyperframe-rust`: PASSED, verdict `25adaaf8a3c3`, commit `4d2977d` on branch `worktree-agent-a878cbaaff7d9f980` (hybrid, about 210 statement lines in Python, limit 220). Not merged yet: merge it together with `hyperframe-py-opt` when that arm is accepted or blocked; the attempt row is already written.
- `impl-hyperframe-py-opt-1` started 17:26 UTC, 60 minute box, attempt 1.
- `impl-jmespath-rust-1` started 17:41 UTC, 60 minute box, attempt 1, hybrid limit 488 statement lines. `jmespath-py-opt` has not started.
- Next in the queue: `hyperframe-py-twin` after both blind arms are merged, `jmespath-py-opt`, `jmespath-py-twin`.
- Benchmarks run from the `referee-v5` clone (`git clone --branch referee-v5` into `~/.cache/rust-rewrite-study/referee/referee-v5`): it records a different output of the `pypy` arm as a note. Verdicts stay on `referee-v4`.
- Briefs: `prompts/worker.md` filled as in the ledger; each main library has `cases/<library>/SURFACE.md` and `cases/<library>/workloads-sample.py` to point at. Hybrid limits: `h11` 411, `docstring-parser` 466, `sortedcontainers` 695; run the referee's `statement_lines` on the original for `hyperframe` and `jmespath`.
- M2 is closed except for the official pilot benchmark (the smoke run passed).

## Next
1. When an arm reports: `scripts/referee.sh <library> <arm> <commit>`. Pass: keep `py-opt` and `rust` on their branches until both are final, then squash both, tag, attempt rows, push. Fail: attempt row, fresh implementer with the minimized divergence; plateau rule after two attempts without progress.
2. Keep two implementer slots busy in the pre-registered order.
3. Benchmarks need a quiet laptop: one block when no implementer runs, at the latest from 21:30 UTC. For each library with accepted arms: stage `original` and the accepted arms from `main` with `SOURCE.json` (see the ledger entry on the pilot), then three runs of `python3 ~/.cache/rust-rewrite-study/referee/referee-v5/referee/__main__.py bench --library L --arms-dir DIR --out bench/manifests/L/laptop-N --fast --environment laptop-fallback`, 60 seconds apart. Then `python3 scripts/analyze.py`.
4. M3 research gate, then M4: results tables, `docs/writeup/`, `docs/HELD.md`.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
