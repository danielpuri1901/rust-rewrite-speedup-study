# M0 research: novelty and frontier practice

Date: 2026-11-28. Skill: `researching-production-systems`. Sources checked with arXiv, Exa and GitHub on this date.

## 1. Decision

Go, with the question narrowed to what is new: several real PyPI libraries, arms built by agents under equal budgets, a same-design Python twin, and a no-rewrite PyPy arm.
The idea of splitting language from algorithm is already published for one hand-written workload, so the study cites that paper and adopts its control.
The loop puts the verifier before the builder, because every strong source names verification as the bottleneck.

## 2. Evidence

- Research-only. arXiv 2610.07931 splits a Rust speedup on one sliding-window scorer with five implementations: language factor 4 to 29, algorithm factor up to 11,652. Verified fact. Effect: the decomposition itself is not new; the study adds a `py-twin` arm to hold the design fixed, and claims novelty only for the multi-library, agent-built setting. https://arxiv.org/abs/2610.07931
- Production-proven. Anthropic's Messages API migration passed about 98% of its tests while only about a quarter of production inputs matched, and an audit found more than 100 weakened assertions in ported tests. Verified fact. Effect: frozen upstream tests by hash, differential comparison against the original as the real check, and no agent access to the oracle. https://www.anthropic.com/research/migrating-api-to-rust
- Production-proven. Anthropic's migration guide requires a judge that passes on the original and fails on deliberately broken code, and it uses adversarial agents to check rewritten tests. Verified fact. Effect: the mutant check and the red-team cheat suite before any implementer runs. https://claude.com/resources/articles/ai-code-migration
- Emerging. Agent ports with unmodified upstream tests and differential fuzzing are now common; one port passed 1,059 upstream tests and still returned no amount for non-ASCII digits until 500,000 fuzz cases found it. Verified fact. Effect: a plain port is not novel, and fuzzing with wide input generators is mandatory. https://medium.com/@yadavshivharakhyadav/i-ported-a-python-library-to-rust-all-1-059-original-tests-passed-and-it-was-still-broken-39a0a973d872
- Research-only. SWE-fficiency reports that top agents reach under 0.23 of expert speedup on 498 optimization tasks in nine Python repositories. Verified fact. Effect: the `py-opt` arm understates what an expert could do in Python, so the language estimate must come from `py-twin`, and `py-opt` is reported as an agent result only. https://swefficiency.com/
- Research-only. GSO aggregates speedups with a harmonic mean because agents gamed a geometric mean with one extreme test, and its leaderboard applies a hack adjustment. Verified fact. Effect: harmonic mean across workloads inside a library, and anti-cheat timing checks. https://arxiv.org/abs/2505.23671

## 3. Design

- One loop: orchestrator, fresh implementer per task, code referee in a separate repository, red team at milestones. Pass or fail comes only from code.
- Five arms per library: `original`, `pypy`, `py-opt`, `rust`, `py-twin`. Equal budgets for `py-opt` and `rust`, and no information flow between them.
- Pre-registration: the library selection rule, workloads, metrics and predictions are committed before the first arm runs.
- Controls for an unattended run: disk floor, wall clock cap, plateau rule, a `STOP` file, no outward action without Daniel, every download logged.
- Main rejected alternative: one deep port of a famous library. It repeats a common genre and cannot support a general claim.

## 4. Validation

1. Run the referee with `original` as the candidate for the pilot library. Pass: zero divergences and all upstream tests green.
2. Run the referee on 50 seeded mutants of the pilot library. Pass: at least 90% caught, and every survivor explained or fixed.
3. Run every red-team cheat as a candidate. Pass: every cheat fails with the expected check named in its verdict.
4. Take the pilot through all five arms and one benchmark job. Pass: a results row in which total equals design factor times language factor on every workload, computed by script from raw samples.

## 5. Unknowns

- Whether GitHub Actions timing noise allows tight intervals for ratios under 2. Open question, answered by the pilot.
- Whether enough top-ranked libraries pass the selection rule in each workload class. Open question, answered by `docs/selection.md`.
- Whether a controlled multi-library study exists outside what arXiv and Exa index. Inference: none found in six targeted searches.

Confidence: medium-high on the process evidence, medium on novelty.
