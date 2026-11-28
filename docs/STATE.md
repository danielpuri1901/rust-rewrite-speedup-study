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
All 18 built arms pass the current referee (`referee-v7` in `oracle.lock`). First attempts: 17 of 18 verdicts passed at the time (`hyperframe-py-twin` included; none failed). After the M3 red-team sweep the oracles of three libraries were widened; 6 arms then failed and all 6 were fixed on a second attempt.

| library | rust | py-opt | py-twin |
|---|---|---|---|
| `mdurl` (pilot) | `25981d44908e` | `f4ada327b903` | `33422be04367` |
| `h11` | `2ed86fd652d6` | `fe32d5199050` | `5423f14e5ae8` |
| `docstring-parser` | attempt 2 `9cd11bca70b1` | `1f7917353c2f` | attempt 2 `4cea28696f50` |
| `sortedcontainers` | attempt 2 `49e38aaa5ec7` | `4e5af8a569c5` | `9f376b8d97f2` |
| `hyperframe` | attempt 2 `3fe673805df7` | attempt 2 `b89663ada102` | attempt 2 `a75b215a6cee` |
| `jmespath` | `cb3f17df0181` | `53c3013bc872` | `2b64bf5388cc` |

The ids are the last passing verdicts (`runs/verdicts/`). `mdurl`, `h11` and `jmespath` were judged under oracles that were not widened; known gaps are in `docs/HELD.md` (`mdurl` and `h11`: undeclared types; `jmespath`: recursion depth). All arms are on `main`; rows in `runs/attempts.jsonl`.

## In progress
- Benchmark block, started 19:33 UTC as one background command: `scripts/bench-library.sh <library> 3 main` for the six libraries in order. Results land in `bench/manifests/<library>/laptop-<n>/manifest.json`. No implementer, referee run or build may run until it ends. Expect it to end between 21:30 and 22:15 UTC.
- If a session restarts while the block runs: check `pgrep -fl referee/__main__`. If nothing runs, see which `bench/manifests/<library>/laptop-<n>` folders have a `manifest.json` and run `scripts/bench-library.sh` again for each library that has fewer than three (the script overwrites that library's three runs).

## Next
1. After the block: `python3 scripts/analyze.py`; read `docs/results/results.md`; check `problems` and `notes` in every manifest; commit `bench/manifests/` and `docs/results/`.
2. M4 write-up in `docs/writeup/2026-11-28-where-the-speedup-comes-from.md`, from the results file only: outcome first; a prediction table; a deviation table (laptop fallback, time boxes, selection readings, source policy, hybrid rule, parity scope, wider oracles and second attempts, referee tags v1 to v7); factors per library with verdicts against the noise band; the log2 decomposition; one cause line per library whose twin is slower than the original; statement lines left in Python per rust arm; what the red team found; limits; prior work (arXiv 2610.07931, the post of 2026-11-22, the Anthropic migration post). Claims only about what was measured here.
3. Update `docs/HELD.md` (the write-up itself is held: nothing is published), mark M4 tasks done, rewrite this file, push, final message.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- The `bench` command ran once on macOS with three arms, before the referee rewrite. It has not run on the rewritten runner, and never with a rust arm.
- No real rust arm has gone through the sandboxed build yet; a scratch arm built in about 20 seconds.
- Laptop timing is noisy when the other session's project runs. The wall-clock check allows a factor of 2, and each benchmark run carries an `original-aa` arm as the noise floor.
- The GitHub Actions workflow in the referee repository has never run, and will not run without credits.
