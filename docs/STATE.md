# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
The first run is done (M4 complete on 2026-11-28), and the CI benchmark rerun is done (2026-11-30). What remains needs Daniel.

## Run clock
First run: 2026-11-28 12:37 to about 22:30 UTC, one stop by the disk kill rule. CI rerun: 2026-11-29 22:08 UTC to 2026-11-30 about 03:00 UTC. No agent, build or benchmark is running.

## Accepted by the referee
All 18 built arms pass `referee-v7` (`oracle.lock`). Later tags change only benchmark and timing code: `referee-v8` (pypy wall-clock is a note), `referee-v9` (CI job stages arms from the study), `referee-v10` (mdurl `parse_format` wall-clock counts), `referee-v11` (wall-clock runs pin glibc malloc thresholds).

| library | rust | py-opt | py-twin |
|---|---|---|---|
| `mdurl` (pilot) | `25981d44908e` | `f4ada327b903` | `33422be04367` |
| `h11` | `2ed86fd652d6` | `fe32d5199050` | `5423f14e5ae8` |
| `docstring-parser` | attempt 2 `9cd11bca70b1` | `1f7917353c2f` | attempt 2 `4cea28696f50` |
| `sortedcontainers` | attempt 2 `49e38aaa5ec7` | `4e5af8a569c5` | `9f376b8d97f2` |
| `hyperframe` | attempt 2 `3fe673805df7` | attempt 2 `b89663ada102` | attempt 2 `a75b215a6cee` |
| `jmespath` | `cb3f17df0181` | `53c3013bc872` | `2b64bf5388cc` |

## Results (GitHub Actions, five jobs per library, `docs/results/results.md`)
Main libraries, original time over arm time: rust 1.20 to 6.90 (geometric mean 2.79, bootstrap 1.58 to 4.66); py-opt 1.04 to 2.74 (1.88); PyPy steady state 1.73 to 5.52 (2.54); py-twin 0.28 to 0.99 (0.48). Four twins are slower than their original and jmespath's is level, so the language factor (3.02 to 8.76) is at least the total everywhere. Pilot `mdurl`: rust 7.50, py-opt 3.51, twin 0.29, language 29.2.
Predictions 2 and 4 failed. Prediction 3 holds in CI (three of five) and failed on the laptop (two of five). Prediction 1 holds by its formula and is not meaningful.
Laptop runs (`laptop-<n>/`) stay as a check: the median factor differs by 7% from CI, the largest by 32% (PyPy on docstring-parser). The pilot's total is 14.94 on the laptop: its URL parser's string search is 10 to 16 times faster on the x86 runners.
Post, updated with the CI numbers on 2026-11-30: https://danielpuri.com/posts/rust-rewrite-speedup.html. Both repositories are public since 2026-11-29.

## In progress
Nothing.

## Next (all need Daniel; see `docs/HELD.md`)
1. Review the orchestrator calls.
2. Decide the scope questions: `str` subclasses and undeclared types, the 50% hybrid rule, the source policy, `cachetools` in the selection.
3. Follow-ups in `TASKS.md`: a red-team sweep of `jmespath` and `mdurl` on declared types, the recursion-depth gap of the `jmespath` oracle.

## Open questions
- Why the twins of `h11`, `docstring-parser`, `hyperframe` and `mdurl` are slower than the originals. Only the `sortedcontainers` twin has a stated cause. Nobody profiled them.
- Why the PyPy arm of `jmespath` gives different output on one workload.
- pyperf medians of mdurl `parse_format-L` vary between CI jobs (rust 17 to 161 us in one run): the runner CPU changes (Intel Xeon, AMD EPYC), and the same glibc page-fault effect may reach some pyperf workers. The median over five jobs absorbs it; pyperf workers do not pin the allocator.

## Known broken
- Known gaps that the referee does not see are in `docs/HELD.md`: undeclared types in `mdurl` and `h11`, the recursion depth model of the `jmespath` rust arm and twin.
- `jmespath` and `mdurl` had no red-team sweep on declared types after acceptance.
- Second attempts started in a tree that held the sibling arm, so blindness rested on the brief for those six attempts.
