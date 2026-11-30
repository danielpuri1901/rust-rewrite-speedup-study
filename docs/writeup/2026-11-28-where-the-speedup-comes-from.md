# How much of a Rust rewrite's speedup is Rust?

Draft of 2026-11-28, kept as written. The published version is https://danielpuri.com/posts/rust-rewrite-speedup.html.
Every number below is from the laptop fallback: one Apple-silicon laptop, three runs per library.
On 2026-11-30 the CI runs replaced them as the primary result: five GitHub Actions jobs per library, in `docs/results/results.md`. The published post carries the CI numbers. The story is the same; the typical factor moved by 7%, and the pilot's total fell from 14.9 to 7.5 because its URL parser's string search is 10 to 16 times faster on the x86 runners.

## Outcome

An AI agent ported five pure-Python libraries to Rust with PyO3 bindings.
A code referee checked every port against the original library.
The ports are 1.3 to 6.5 times faster than the originals, with a geometric mean of 2.65.
On the pilot library, a small URL codec, the port is 14.9 times faster.

The same agent, limited to pure Python, made the same five libraries 1.0 to 2.8 times faster, with a geometric mean of 1.87.
On one library the optimized Python has a higher factor than the Rust port.

The design of each Rust port, written back in pure Python, is slower than the original in every library.
The redesign did not help.
With the design held fixed, Rust is 2.7 to 9.2 times faster than Python on the main libraries, and 30 times on the pilot.
The whole gain came from the language, and part of that gain paid for a design that is worse in Python.

PyPy ran the unchanged originals 1.5 to 5.4 times faster at steady state.
In one cold process it was about as fast as CPython.

The referee needed two rounds of red-team attacks.
Six of the 18 accepted arms were wrong on edge inputs and passed anyway, until the tests were widened.
All six were fixed on a second attempt.

## What was measured

Each library has five arms with the same public behavior.

| arm | what it is |
|---|---|
| `original` | upstream at a pinned commit on CPython 3.13 |
| `pypy` | the same source on PyPy 3.11 |
| `py-opt` | pure Python, made as fast as the agent could, blind to the other arms |
| `rust` | a Rust port with PyO3 bindings, blind to the other arms |
| `py-twin` | pure Python that follows the accepted Rust design function by function |

A factor is a ratio of median times.
Above 1 means the second arm is faster.

| factor | ratio | meaning |
|---|---|---|
| total | original / rust | what a port post reports |
| design | original / py-twin | what the redesign gives with the language held at Python |
| language | py-twin / rust | what Rust gives with the design held fixed |
| stay | original / py-opt | what the agent gets without leaving Python |
| runtime | original / pypy | what a JIT gives with no rewrite |

The total is the design factor times the language factor on every benchmark.
The largest error of that identity in the data is 2.2e-16.

The libraries came from a fixed rule applied to the 200 most downloaded PyPI packages (`docs/selection.md`).
The pilot is `mdurl`.
The main libraries are `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe` and `jmespath`.
Each library has three workloads at three input sizes.

## Results

Median over three runs, with the range over runs in brackets.

| library | total | design | language | stay | runtime, steady state | PyPy, cold process |
|---|---|---|---|---|---|---|
| `mdurl` (pilot) | 14.94 [14.91, 15.10] | 0.54 [0.54, 0.54] | 30.37 [30.26, 30.55] | 4.00 [3.94, 4.08] | 0.71 [0.71, 0.71] | 0.66 [0.65, 0.66] |
| `h11` | 3.03 [3.00, 3.04] | 0.25 [0.25, 0.25] | 9.21 [9.14, 9.22] | 2.07 [2.07, 2.07] | 1.65 [1.63, 1.65] | 0.95 [0.94, 0.95] |
| `docstring-parser` | 3.63 [3.62, 3.64] | 0.59 [0.59, 0.59] | 5.85 [5.85, 5.86] | 2.81 [2.79, 2.83] | 1.55 [1.53, 1.56] | 0.83 [0.81, 0.85] |
| `sortedcontainers` | 1.31 [1.31, 1.31] | 0.26 [0.26, 0.27] | 4.48 [4.47, 4.48] | 1.04 [1.03, 1.04] | 1.46 [1.45, 1.46] | 1.14 [1.12, 1.14] |
| `hyperframe` | 1.39 [1.38, 1.40] | 0.52 [0.52, 0.52] | 2.67 [2.66, 2.69] | 1.48 [1.46, 1.49] | 5.37 [5.26, 5.48] | 1.15 [1.13, 1.18] |
| `jmespath` | 6.45 [6.40, 6.49] | 0.91 [0.91, 0.92] | 7.28 [7.25, 7.30] | 2.57 [2.56, 2.59] | 2.37 [2.37, 2.41] | 1.08 [1.06, 1.09] |

Each run also timed a second copy of the original against the first.
That noise band is within 1% in every library.
A factor is called "not distinguishable" when its range touches the band or its median is within 10% of 1.
Two factors are not distinguishable: the stay factor of `sortedcontainers` (1.04) and the design factor of `jmespath` (0.91).
With three runs, nothing here is a significance test.

Geometric means over the five main libraries, with a bootstrap interval over libraries:

| factor | geometric mean |
|---|---|
| total | 2.65 [1.59, 4.41] |
| design | 0.45 [0.30, 0.69] |
| language | 5.42 [3.64, 7.66] |
| stay | 1.87 [1.34, 2.55] |
| runtime | 2.16 [1.53, 3.51] |

Five libraries are a small sample.
Read these means as a description of that sample.

### The decomposition

In log2 units the total is the sum of the design term and the language term.

| library | log2 total | log2 design | log2 language |
|---|---|---|---|
| `mdurl` | 3.90 | -0.89 | 4.92 |
| `h11` | 1.60 | -1.99 | 3.20 |
| `docstring-parser` | 1.86 | -0.76 | 2.55 |
| `sortedcontainers` | 0.39 | -1.92 | 2.16 |
| `hyperframe` | 0.48 | -0.95 | 1.42 |
| `jmespath` | 2.69 | -0.13 | 2.86 |

The design term is negative in every library.
The pre-registered "language share" is ln(language) / ln(total).
It is above 1 everywhere (median 2.00 on the main libraries), so it is not a share of anything.
This report uses the two terms and drops the share.
The language term is measured on the Rust arm's design only.

### Input size

The total factor is almost flat across input sizes on the main libraries.
`h11` goes from 2.77 at the small size to 3.21 at the large size.
`hyperframe` stays at 1.38 to 1.39.
`jmespath` is 6.50, 7.00 and 5.95.
Only the pilot shows a clear rise: 12.07, 15.17, 19.60.
The cost of crossing into Rust is not what limits these ports.

## Why the totals are small

The upstream tests of the main libraries use Python-level objects and internals.
`h11` tests import private modules.
`sortedcontainers` tests read the internal lists.
`hyperframe` and `docstring-parser` return objects whose classes, attributes and pickling are part of the behavior.
A drop-in port must keep all of that, so each Rust arm is a hybrid.

Statement lines that stayed in Python in each Rust arm:

| library | original | Python layer of the rust arm | share |
|---|---|---|---|
| `mdurl` | 297 | 34 | 11% |
| `h11` | 822 | 260 | 32% |
| `docstring-parser` | 933 | 416 | 45% |
| `sortedcontainers` | 1391 | 666 | 48% |
| `hyperframe` | 440 | 211 | 48% |
| `jmespath` | 977 | 341 | 35% |

The pilot takes strings and returns strings, and its port is 14.9 times faster.
`sortedcontainers` must keep its data in live Python lists and compare arbitrary Python objects, and its port is 1.31 times faster.
`hyperframe` must build the same Python frame objects, and its port is 1.39 times faster, below the optimized Python at 1.48.
The red-team sweep gave rough shares of profile time that still run in Python: about 15% for `h11`, 10% for `docstring-parser`, 25 to 30% for `sortedcontainers`, 10% for `hyperframe`.
Those shares come from one profiling pass by the red team and are not in the results file.

## Why the twins are slower

Only one twin was explained by the agent that wrote it, and the orchestrator profiled none of them.

- `sortedcontainers` (design 0.26): the Rust design replaces C `bisect` with hand-written bisection. That is cheap in Rust and slow in Python. This cause is from the twin's report.
- `mdurl` (design 0.54): the twin is level with the original on `encode` (1.03 to 1.31), a little slower on `decode` (0.88 to 0.89) and much slower on `parse_format` (0.27 to 0.29). Not explained.
- `h11` (design 0.25), `docstring-parser` (0.59), `hyperframe` (0.52): not explained. The notes of these twins say that hand-written scans and per-call wrapper functions stand where the original uses regular expressions, bytes methods and plain attribute access.
- `jmespath` (design 0.91, not distinguishable from 1): the Rust design compiles the syntax tree once into a node tree, which also works in Python.

A likely common pattern, not tested here: an idiomatic Python library leans on C code inside the interpreter.
A Rust design leaves that C code, because Rust loops are fast.
Written back in Python, the same design loses the C code and gets nothing in return.

## Predictions

These were written before any measurement.

| prediction | result |
|---|---|
| 1. The median language share is at least 0.7. | Holds by the formula (2.00), for a reason the prediction did not expect: the design factor is below 1, so the share is not meaningful. |
| 2. The stay factor is under 2 for most libraries. | Fails. It is under 2 in two of five main libraries. |
| 3. PyPy with no change beats `py-opt` on most libraries. | Fails. PyPy is ahead in two of five (`sortedcontainers`, `hyperframe`). |
| 4. The Rust speedup at the smallest size is less than half of its speedup at the largest. | Fails. The total is almost flat across sizes. |

## The referee, and what broke it

Pass or fail came only from code: frozen upstream tests, a differential fuzz against the original with fresh seeds, purity checks, and timing checks.

Before any arm ran, a red-team agent wrote 27 cheating candidates for the pilot.
Thirteen passed the first referee.
The candidate's code ran inside the measuring process with full file access.
Its build script ran unchecked.
Timing facts came from the candidate itself.
The referee was rebuilt with a sandbox around every process that runs an arm, an install that copies the package and runs no build script, a static source policy, and a wall-clock check on fresh inputs timed from outside.
After that, all 28 cheats were rejected.

Mutation testing measured each oracle: 46 to 50 of 50 seeded mutants were caught per library, and every survivor was an equivalent mutant.

All 18 arms then passed on their first attempt, in 9 to 39 minutes each.
That looked too good, and it was.
A second red-team sweep, after acceptance, found real differences on declared argument types in three libraries: lone surrogates and regex metacharacters in `docstring-parser`, a slice step near the integer limit in `sortedcontainers`, pickling, the class hierarchy and unusual memoryviews in `hyperframe`.
The generators were widened with those cases.
Six arms then failed: the Rust arms of all three libraries, the twins of two, and one optimized Python arm.
All six passed a second attempt in 4 to 19 minutes.
The benchmark numbers above are from the repaired arms.

A high mutation score did not mean that the fuzz generators covered the input space.
Exact parity can also cost speed: the author of the `hyperframe` port measured 1.4 to 1.6 times before the repair and 1.27 to 1.5 times after it, on the same laptop.

## Deviations from the plan

| what | planned | done | when and why |
|---|---|---|---|
| timing environment | five GitHub Actions jobs per library | three runs on one laptop | during the run; the account had no CI credits |
| interval | bootstrap over jobs | range over three runs | follows from the line above |
| time boxes | 90 minutes for `py-opt` and `rust`, 45 for `py-twin` | 60 and 30 | before the pilot; to fit a 12 hour cap |
| selection rule | walk the ranking | ranks 1 to 200, ten readings fixed and written down | before any arm ran |
| source policy | not in the design | arms may not import or touch what the original does not use | after the first red-team round, before any arm ran |
| hybrid Rust arms | "a drop-in package, free to redesign" | at most 50% of the original's statement lines may stay in Python | before the main libraries' arms ran |
| parity scope | same value, type and exception class | declared, exact argument types only | fixed in the pilot's generators before any arm ran |
| oracles | frozen while implementers work | widened for three libraries after acceptance; six arms judged again and repaired | after the second red-team sweep |
| language share | headline metric | reported, marked not meaningful | after the data showed design factors below 1 |

## Limits

- One laptop, three runs. The numbers are development-grade until a CI rerun.
- One model family built every arm and the referee.
- The source policy narrowed `py-opt`. One implementer reported that it blocked two optimizations in `hyperframe`. An expert without that policy could do better.
- `py-opt` shows what this agent reached in under an hour, not what Python can reach.
- The 50% rule for hybrid ports is a judgment call. A port that broke the object model could be much faster and would no longer be a drop-in.
- Known gaps that the referee does not see are listed in `docs/HELD.md`: `str` subclasses and undeclared types in `mdurl` and `h11`, and the recursion depth model of the `jmespath` port. The `jmespath` and `h11` oracles were not widened.
- The PyPy arm of `jmespath` gave different output from CPython on one workload. This was not investigated.
- CPU-bound libraries only. Nothing here speaks about I/O-bound tools.
- Five libraries from one mechanical rule. `cachetools` and `python-multipart` were rejected by a reading of the rule that a reviewer may not share.

## Prior work

The idea of splitting a Rust speedup into language and algorithm is not new.
arXiv 2610.07931 does it on one hand-written workload with a same-algorithm control.
A post of 2026-11-22 at blog.coship.fyi/blog/fast-nothing does it on one workload with a Python port of the Rust logic.
Anthropic's post of 2026-11-25 on its Python-to-Rust migration reports the production case.
This study adds the setting: several real libraries chosen by rule, arms built by agents under equal budgets, a referee in code, and the three control arms together.
It does not claim the decomposition or the twin idea.
It does not claim that agent ports are fast.

## Reproduce

- Study repository: `rust-rewrite-speedup-study`. Referee repository: `rust-rewrite-referee`, tags `referee-v1` to `referee-v8`.
- Accepted arms: `cases/<library>/<arm>/` on `main`, with tags `accepted/<task>`.
- Verdicts: `runs/verdicts/`. Attempts: `runs/attempts.jsonl`.
- Raw benchmark samples and manifests: `bench/manifests/<library>/laptop-<n>/`.
- Tables: `python3 scripts/analyze.py`.
- One library's benchmark: `scripts/bench-library.sh <library>`.
