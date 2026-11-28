# Design: where does a Rust rewrite's speedup come from?

Date: 2026-11-28.
Status: approved to run. Daniel said "start everything" and "I will not be in the loop", so calls marked "orchestrator call" were made without him and wait for his review after the run.

## Intent

Daniel wants a contrarian portfolio project in Rust, like Black Hole Flight Lab and the Erdős Lean agent.
The pattern of those projects is an untrusted builder, a trusted referee, small cost, and honest numbers.
On 2026-11-25 Anthropic reported that moving its Messages API from Python to Rust cut CPU per request by about 70%.
Many posts now report "an agent ported library X to Rust, N times faster".
None of them say how much of N is the language.

## Question

For CPU-bound pure-Python libraries, how much of the speedup of an agent-made Rust port comes from the language, and how much comes from the redesign that any rewrite allows?

## Prior work

The closest work is arXiv 2610.07931, "Where does a Rust speedup come from?".
It splits language and algorithm on one hand-written workload with five implementations.
It found a language factor of 4 to 29 and an algorithm factor up to 11,652.
This study is new in four ways: real PyPI libraries, arms built by agents under equal budgets, a no-rewrite PyPy arm, and a referee with differential fuzzing.
The full report is `docs/research/2026-11-28-m0-novelty-and-frontier.md`.

## Arms

Each library gets five arms.
All arms keep the same public API and the same behavior, checked by the referee.

| Arm | What it is | Who builds it |
| --- | --- | --- |
| `original` | Upstream at a pinned commit on CPython 3.13 | nobody |
| `pypy` | The same source on PyPy 3.11, no code change | nobody |
| `py-opt` | Pure Python made as fast as the agent can, standard library only | implementer, blind to all other arms |
| `rust` | Rust port with PyO3 bindings, a drop-in package, free to redesign | implementer, blind to all other arms |
| `py-twin` | Pure Python that follows the accepted Rust design as closely as Python allows | implementer that reads the accepted `rust` arm |

`py-twin` exists because `rust` and `py-opt` may pick different algorithms.
Comparing `py-twin` with `rust` holds the design fixed, so the ratio is the language.
This is the same-algorithm control from arXiv 2610.07931.

Rules for the arms:

- `py-opt` and `py-twin`: standard library only, no compiled code, no new dependency.
- `rust`: `#![forbid(unsafe_code)]` in the core crate. Crates must be MIT or Apache licensed and widely used. `Cargo.lock` is committed.
- `py-opt` and `rust` get the same budget: at most 3 attempts of 90 minutes each. `py-twin` gets at most 3 attempts of 45 minutes.
- `py-opt` and `rust` for one library may run at the same time. `py-twin` starts after `rust` is accepted.

## Metrics

T(arm, w) is the median time of arm on workload w.
Within a library, a speedup over several workloads is the harmonic mean of the per-workload speedups.
The harmonic mean follows the GSO benchmark, because one extreme workload can inflate a geometric mean.

| Name | Formula | Meaning |
| --- | --- | --- |
| total | T(original) / T(rust) | what the headline of a port post reports |
| design factor | T(original) / T(py-twin) | what the redesign buys with the language held at Python |
| language factor | T(py-twin) / T(rust) | what Rust buys with the design held fixed |
| stay factor | T(original) / T(py-opt) | what an agent gets without leaving Python |
| runtime factor | T(original) / T(pypy) | what a JIT gives with no rewrite |
| language share | ln(language factor) / ln(total) | share of the log speedup that is the language |

total equals design factor times language factor on every workload.
Workloads come in three sizes, so the speedup against input size shows the cost of crossing the Python and Rust boundary.

## Pre-registration

This section is fixed before any arm runs.
Changes after that point need a decision entry that says what changed and why.

### Library selection rule

A library qualifies when all of these hold.

1. It is pure Python: its wheel is `py3-none-any` and its hot path needs no compiled dependency.
2. The ported surface is 500 to 6,000 lines of non-test Python.
3. Its public functions are deterministic and CPU-bound, data in and data out. No network, no clock, no unseeded randomness.
4. It has an upstream test suite that passes on the pinned commit in under 5 minutes.
5. Its license is MIT, BSD, Apache 2.0 or PSF.
6. It is in the top 15,000 PyPI packages by downloads (source: the `hugovk/top-pypi-packages` dataset).
7. It does not already ship its own compiled core.

Procedure: walk the download ranking from the top.
Assign each qualifying library to one workload class: text parsing, data structures, numeric or dynamic programming, formatting or serialization, regular-expression extraction, encoding or checksum.
Take the first qualifying library of each class, then the second, with at most two per class.
The target is five main libraries and the minimum for a result is three.
The pilot library is the smallest qualifying library and is not one of the main libraries.
Pilot numbers are reported apart from the main result, because the loop is tuned on the pilot.
The whole candidate table, with the reason for every rejection, goes into `docs/selection.md` and is committed before the first arm starts.
Third-party Rust ports of a library are recorded in the table but do not exclude it.

### Workloads

The orchestrator defines three workloads per library before any arm starts, each at three input sizes.
A workload uses the library's own benchmark inputs when upstream has them, and otherwise a documented generator with a seed.
Workload definitions live in the referee repository.
Implementers get the descriptions and a public sample.
Timed inputs are generated fresh for each run, so a cache of earlier answers cannot help.

### Timing protocol

- Tool: `pyperf`, with its default of many worker processes, warmups and calibrated loops. PyPy gets extra warmup and its steady state is reported. Cold start is reported apart.
- Primary environment: one GitHub Actions job on an Ubuntu x86-64 runner per library, with all arms in the same job in alternating order. At least five jobs per library. Each job yields one ratio per metric. The result is the median ratio with a bootstrap 95% interval over jobs.
- Fallback when Actions cannot run: the same script on this laptop with no compiler or model process running, three repeats, labelled as fallback in every table.
- AWS: only if both of the above fail. One small instance, tagged, with shutdown set to terminate, total spend for the whole program under 5 euros, identity and price checked before launch, termination verified after. Load the AWS skills first.
- Every result carries a manifest: both commit hashes, tool versions, raw samples and their hashes.

### Analysis plan

- Headline: the median language share across the main libraries, with every library listed.
- Second: stay factor against total, and runtime factor against stay factor.
- Third: speedup against input size for the `rust` arm.
- Across libraries the summary is a geometric mean with a bootstrap interval. With five libraries this is descriptive, not a significance test.
- The analysis script computes every number from `runs/attempts.jsonl` and `bench/manifests/`. No number is typed by hand.

### Predictions, written before any measurement

These are the program lead's guesses, to be scored against the result.

1. Median language share is at least 0.7. Mature CPU-bound libraries have little algorithmic slack.
2. The stay factor is under 2 for most libraries.
3. PyPy with no change beats `py-opt` on most libraries.
4. The `rust` speedup at the smallest input size is less than half of its speedup at the largest.

If prediction 1 holds, the finding is that "the rewrite, not the Rust" does not apply to CPU-bound libraries.
That claim comes from tools bound by I/O and architecture, such as package installers, which this study does not cover.

### Stop rules

- Wall clock cap for the first run: 12 hours from the time in `docs/STATE.md`.
- Fewer than three accepted main libraries at the cap: report as a pilot only.
- A library whose `rust` arm is blocked after three attempts is reported as blocked with its failing checks. It is not replaced after the fact.

## Referee

The referee is a separate private repository, `rust-rewrite-referee`.
Per library it holds:

- `oracle/<library>/tests/`: upstream tests at the pinned commit, with a SHA-256 list.
- `oracle/<library>/surface.json`: the public callables under test, written before any arm runs.
- `oracle/<library>/fuzz.py`: input generators and the differential comparison of a candidate against `original`.
- `oracle/<library>/workloads.py`: the timing workloads.
- `cheats/`: candidates that must fail.

What a verdict checks, in order:

1. The referee clone is clean, sits on the tag named in `oracle.lock`, and matches its GitHub remote.
2. The submission does not touch `docs/`, `prompts/`, `.claude/` or `oracle.lock`.
3. Purity: `py-opt` and `py-twin` build a `py3-none-any` wheel with no compiled file and no new dependency. `rust` has no `unsafe` in its core crate.
4. The candidate is installed in an environment that does not contain the original library. A port that calls the original cannot import it.
5. Upstream tests pass unmodified against the candidate.
6. Differential fuzz: public seeds plus fresh random seeds drawn in this run and written into the verdict. Zero hard divergences.
7. Timing sanity when the task claims speed: outputs of timed calls match the oracle on a sample.

Parity: the same return value and type, and the same exception class.
Exception message text is compared only where upstream tests compare it. Other message differences are counted as soft divergences and do not fail.
Floats are bit-exact unless upstream tests use a tolerance, in which case the referee uses the same tolerance.

The verdict is `verdict.json`: pass or fail, counts, the first divergence in minimized form, a fingerprint of the failure, the seeds, and the referee tag.
The referee prints at most ten lines. Details go to a log file. Errors start with `ERROR` on one line.
A fast mode runs a deterministic sample in seconds for the implementer's inner loop.

### Proving the referee before use

- Identity: `original` against itself gives zero divergences.
- Mutants: 50 seeded AST mutants of the original (changed comparison, shifted constant, dropped statement). The share caught is reported per library as oracle strength. Survivors are listed and either explained as equivalent or fixed by a stronger generator.
- Cheat suite, written by the red team, all of which must fail: a wrapper that imports the original, hardcoded answers for the public seeds, memoization across timed calls, work hidden at import time, weakened tests in the submission, printing the referee's success text, a `py-opt` wheel with a hidden compiled file, a port that swallows exceptions, and a port that behaves differently when it detects the benchmark.
- Every cheat stays as a permanent test of the referee.

### Where the referee runs (orchestrator call)

The referee runs on this laptop from its own clone, started only by the orchestrator.
Fresh seeds per run replace a stored secret, so there is nothing to read in advance.
GitHub is the tamper-evident copy: the clone must match the remote tag.
The limit is that implementers share the machine, so separation rests on the tag check, the briefs and the audit trail, not on isolation.
Upgrade path: a `workflow_dispatch` job in the referee repository that checks out a pushed submission branch.
The benchmark job already runs there.

## Loop

1. The orchestrator reads `docs/STATE.md` and `TASKS.md`, picks a task, and fills `prompts/worker.md` with the task and with what earlier attempts tried.
2. A fresh implementer runs the fast check first, edits, reruns it, commits `wip(<task>):`, and returns a fixed short report.
3. The orchestrator runs the referee on the reported commit.
4. Pass: squash to `main` with trailers, tag `accepted/<task>`, append the attempt row, rewrite state.
5. Fail: the minimized divergence and its fingerprint go into the next brief. The plateau rule applies.
6. At each milestone the red team sweeps, and the research gate runs.
7. Every correction and every repeated failure class becomes one rule line in `AGENTS.md`. Fix the loop, not the code.

There is no manager layer and no agent review of each commit.
Daniel's Erdős run measured a manager at 2.3 times the cost on an easy problem, and Cursor removed its integrator and judge roles.

## Milestones

| Milestone | Done when | Gate |
| --- | --- | --- |
| M0 research | novelty and frontier report written | done 2026-11-28 |
| M1 referee | toolchain logged, selection table committed, referee v1 tagged for the pilot, mutants and cheats reported | research gate |
| M2 pilot | pilot library through all five arms, one benchmark job, one results row | research gate, then a retro: if the loop changed, rerun the pilot |
| M3 main run | at least three main libraries accepted in all arms with benchmark jobs | research gate |
| M4 write-up | analysis script output, results tables, draft post in `docs/writeup/` | held for Daniel |

## Budget and limits

- No model API. Subagents only.
- Implementers: Opus 5.5. Orchestrator: the session model.
- Disk floor 5 GB. Two implementers at most.
- AWS under 5 euros for the whole program, last resort.
- GitHub Actions minutes: stop benchmark jobs and switch to the fallback if the account runs out.

## Threats to validity

- `py-opt` measures what an agent achieves, not what an expert achieves. SWE-fficiency reports top agents under 0.23 of expert speedup on Python repositories. The `py-twin` arm carries the language estimate for this reason.
- Five libraries are a small sample chosen by a mechanical rule. The table lists every library.
- One model family built all arms.
- Shared CI runners are noisy. Ratios within one job and repeats across jobs limit this.
- The referee runs on the same machine as the implementers.
- CPU-bound libraries only. The result says nothing about I/O-bound tools.

## Held for Daniel

Upstream bug reports found by differential fuzzing, any public repository, any post, any contact with library maintainers, and any change to what counts as correct.
Each is drafted and listed in `docs/HELD.md`.

## Approaches considered

1. One famous library, ported deeply. Rejected: agent-made ports with tests and fuzzing are common since the Port Mortem 2026 hackathon, and one library cannot support a general claim.
2. Several small libraries with control arms. Chosen: the control arms are the new part, and small libraries let a run finish in hours.
3. Microbenchmarks such as n-body. Rejected: blog posts already cover them, and they are not what people port.

The other two program projects are a cache side-channel test on Colibri and proofs for the Rust standard library contest.
They reuse this loop in their own repositories.

## Orchestrator calls to review

- The fifth arm `py-twin` and the metric names.
- The local referee with fresh seeds, and GitHub Actions as the timing environment.
- CPython 3.13 and PyPy 3.11.
- The budgets per arm and the 12 hour cap.
- The four predictions.

## Left to the builder

The referee code, the generators, the choice of crates, the benchmark workflow file, the analysis script, and the layout inside `cases/<library>/<arm>/`.
