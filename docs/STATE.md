# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
The first run is done: milestone M4 is complete. What remains needs Daniel.

## Run clock
Run start: Sat Nov 28 12:37:40 UTC 2026. Cap: Sun Nov 29 00:37:40 UTC 2026.
Stopped once at 13:50 UTC by the disk kill rule (leaked referee temp files, fixed) and restarted at 14:03 UTC.
M4 was complete at about 22:30 UTC. No agent, build or benchmark is running.

## Accepted by the referee
All 18 built arms pass the current referee (`referee-v7` in `oracle.lock`; `referee-v8` differs only in the benchmark command).

| library | rust | py-opt | py-twin |
|---|---|---|---|
| `mdurl` (pilot) | `25981d44908e` | `f4ada327b903` | `33422be04367` |
| `h11` | `2ed86fd652d6` | `fe32d5199050` | `5423f14e5ae8` |
| `docstring-parser` | attempt 2 `9cd11bca70b1` | `1f7917353c2f` | attempt 2 `4cea28696f50` |
| `sortedcontainers` | attempt 2 `49e38aaa5ec7` | `4e5af8a569c5` | `9f376b8d97f2` |
| `hyperframe` | attempt 2 `3fe673805df7` | attempt 2 `b89663ada102` | attempt 2 `a75b215a6cee` |
| `jmespath` | `cb3f17df0181` | `53c3013bc872` | `2b64bf5388cc` |

All 18 first attempts passed the referee of their time. A red-team sweep after acceptance found divergences on declared types; three oracles were widened, 6 arms failed and all 6 were repaired on a second attempt.

## Results (laptop fallback, three runs per library, `docs/results/results.md`)
Main libraries, original time over arm time: rust 1.31 to 6.45 (geometric mean 2.65); py-opt 1.04 to 2.81 (1.87); PyPy steady state 1.46 to 5.37 (2.16), cold process about 1; py-twin 0.25 to 0.91, so every twin is slower than its original and the language factor (2.67 to 9.21) is larger than the total. Pilot `mdurl`: rust 14.94, py-opt 4.00, twin 0.54.
Predictions 2, 3 and 4 failed. Prediction 1 holds by its formula and is not meaningful.
Draft write-up: `docs/writeup/2026-11-28-where-the-speedup-comes-from.md`. Published version, at Daniel's request on 2026-11-29: https://danielpuri.com/posts/rust-rewrite-speedup.html (labelled preliminary).
Both repositories are public since 2026-11-29 at Daniel's request, and the post links them.

## In progress
CI benchmark rerun at Daniel's word (2026-11-29). Five main libraries have five `github-actions` runs each in `bench/manifests/<library>/ci-<job>/` (tag `referee-v9`). mdurl failed on a mis-sized wall-clock check, fixed in `referee-v10`, and is running again (run `46320333434`). After it: analysis, write-up, post, this file.

## Next (all need Daniel; see `docs/HELD.md`)
1. Review the orchestrator calls. The write-up is live on danielpuri.com as a preliminary result, and both repositories are public.
2. Decide the scope questions: `str` subclasses and undeclared types, the 50% hybrid rule, the source policy, `cachetools` in the selection.
3. Follow-ups in `TASKS.md`: CI rerun of the benchmarks with five jobs per library, a red-team sweep of `jmespath` and `mdurl` on declared types, the recursion-depth gap of the `jmespath` oracle.

## Open questions
- Why the twins of `h11`, `docstring-parser`, `hyperframe` and `mdurl` are slower than the originals. Only the `sortedcontainers` twin has a stated cause. Nobody profiled them.
- Why the PyPy arm of `jmespath` gives different output on one workload.

## Known broken
- The GitHub Actions benchmark workflow in the referee repository has never run. Credits no longer block it: standard runners are free for public repositories. It still needs Daniel's word and a `submissions/` staging step.
- Known gaps that the referee does not see are in `docs/HELD.md`: undeclared types in `mdurl` and `h11`, the recursion depth model of the `jmespath` rust arm and twin.
- `jmespath` and `mdurl` had no red-team sweep on declared types after acceptance.
- Second attempts started in a tree that held the sibling arm, so blindness rested on the brief for those six attempts.
