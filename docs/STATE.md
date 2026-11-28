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
First-attempt verdicts: 17 of 17 passed (pilot under `referee-v1`, main libraries under `referee-v3` and `referee-v4`). After the M3 red-team sweep the oracles of three libraries were widened (`referee-v6`, `referee-v7`), and the arms are judged again. Status under the current referee (`referee-v7` in `oracle.lock`):

| library | rust | py-opt | py-twin |
|---|---|---|---|
| `mdurl` (pilot) | pass `25981d44908e` | pass `f4ada327b903` | pass `33422be04367` |
| `h11` | pass `2ed86fd652d6` | pass `fe32d5199050` | pass `5423f14e5ae8` |
| `docstring-parser` | attempt 2 pass `9cd11bca70b1` (attempt 1 fails v7 with 1,301 hard) | pass again under the wider oracle `1f7917353c2f` | attempt 2 pass `4cea28696f50` (attempt 1 fails v7 with 566 hard) |
| `sortedcontainers` | attempt 2 pass `49e38aaa5ec7` (attempt 1 fails v6 with 252 hard) | pass again under the wider oracle `4e5af8a569c5` | pass again under the wider oracle `9f376b8d97f2` |
| `hyperframe` | attempt 2 pass `3fe673805df7` (attempt 1 fails v6 with 1,059 hard) | attempt 2 pass `b89663ada102` (attempt 1 fails v6 with 237 hard) | attempt 1 fails v6 (789 hard); attempt 2 running |
| `jmespath` | pass `cb3f17df0181` | pass `53c3013bc872` | pass `2b64bf5388cc` |

`mdurl`, `h11` and `jmespath` oracles were not widened: the sweep found nothing on declared types for `h11`, and `mdurl` and `jmespath` had no sweep of that kind (`mdurl` findings are all on undeclared types). All accepted arms are on `main`; rows in `runs/attempts.jsonl`; verdict files in `runs/verdicts/`.

## In progress
- `impl-hyperframe-py-twin-2` (30 minute box, started 19:23 UTC) is the only implementer running and the only arm that does not pass the current referee.
- All re-judgments under the wider oracle are done and have attempt rows.
- Nothing is queued. A known gap of the `jmespath` oracle (recursion depth) is in `docs/HELD.md`.
- Benchmark block: `scripts/bench-library.sh <library>` for `mdurl`, `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`, `jmespath`, one after the other, with no implementer running. Results land in `bench/manifests/<library>/laptop-<n>/`. Briefs: as for `sortedcontainers-rust` attempt 2 in the ledger, with the finding classes from `runs/redteam/<library>/README.md` and the smallest divergence from the failing verdict.
- HARD STOP for second attempts: 20:45 UTC. After that no implementer runs. An arm that is not fixed is benchmarked in its `referee-v4` form and reported as "accepted under v4, fails under the wider oracle" with its known divergences.

## Next
1. Verdict for each returning arm with `scripts/referee.sh`; pass: squash to `main`, tag `accepted/<task>-attempt-2`, attempt row. Second attempts of `rust` and `py-opt` may merge at once: both siblings were accepted before.
2. Benchmark block from 20:45 UTC at the latest, with no implementer running: for each of the six libraries stage `original`, `py-opt`, `rust`, `py-twin` from `main` into a scratch folder with `SOURCE.json` (see the ledger entry on the pilot benchmark), then three runs, 60 seconds apart, of `python3 ~/.cache/rust-rewrite-study/referee/<newest tag>/referee/__main__.py bench --library L --arms-dir DIR --out bench/manifests/L/laptop-N --fast --environment laptop-fallback` (clone the newest tag into that cache folder first). Expect about 7 to 10 minutes per run. Then `python3 scripts/analyze.py`.
3. M4: `docs/writeup/` draft from `docs/results/results.md` (prediction table, deviation table, one cause line per library whose twin is slower, statement lines left in Python, limits), update `docs/HELD.md`, rewrite this file, final message.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
