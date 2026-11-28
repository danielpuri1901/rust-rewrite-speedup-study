# M1 research: differential testing and fair benchmarking

Date: 2026-11-28. Skill: `researching-production-systems`. Sources checked with Exa and the arXiv MCP on this date.

## 1. Decision

Keep the referee and the benchmark design, and make four changes before the pilot benchmark job.
Run an A/A job to measure runner noise, set PyPy warmups from raw values, measure the boundary cost with a no-op call, and check call-shape parity (None, keywords, exception type) in the fuzz oracle.
Do not claim any ratio smaller than the noise floor that the A/A job shows.

## 2. Evidence

- Emerging. Core CPython developers ran an A/A test on GitHub-hosted runners: an improvement had to be 5% to count 90% of the time, against 2.5% on bare metal. Base must be rerun beside head each time, and cloud noise moves as step changes. Verified fact. Effect: ratios under about 1.1 are not claimable from the pilot job; interleave arms per workload, which the design already says. https://github.com/faster-cpython/ideas/issues/480
- Emerging. A CI benchmarking guide measured identical code: single runs flagged a false regression in 5 to 17 of 30 comparisons, interleaved pairs with a bootstrap interval cut that to 0 to 1, but caught a real 17% slowdown only 12 of 30 times. Verified fact (one machine). Effect: five jobs per library may be too few for ratios near 1; size the job count from the A/A spread. https://async-concurrency.com/resilience-cancellation-error-handling/load-testing-and-benchmarking/running-benchmarks-in-ci-without-flaky-results/
- Production-proven. pyperf defaults for a JIT are 6 processes, 10 values per process and 10 warmups, and its docs say it cannot warm up until stable and that some benchmarks never stabilize. They advise against forcing JIT thresholds. Verified fact. Effect: for `pypy`, save raw JSON, run `pyperf dump`, and report the warmup count used; never set `--jit threshold=1`. https://pyperf.readthedocs.io/en/stable/run_benchmark.html and https://pyperf.readthedocs.io/en/stable/runner.html
- Production-proven. PyO3 maintainers measure a no-op PyO3 call at about 25 ns against 19 ns for a Python call in early 2024, and say from release 0.22 it is consistently faster. Argument conversion still costs extra. Verified fact. Effect: at the smallest input size the boundary cost is the argument conversion, not the call. Pin the PyO3 version and time a no-op and a convert-only function as boundary controls. https://github.com/PyO3/pyo3/issues/3787
- Emerging. Tools that gate agent ports on recorded calls compare floats within 1e-9, require the same exception type, and add edge inputs such as NaN, non-ASCII text and 16 times larger inputs. A replay of recorded calls found a binding that rejected `None` where Python accepted it. Verified fact. Effect: add `None`, keyword-argument and default-argument calls to the `mdurl` fuzz generator, and compare exception type and message. https://gittested.com/reviews/rust-anything/ and https://github.com/EL4CTEO/fast-anything
- Emerging. A testing spec for algorithm work caps listed equivalent mutants at 5% of mutants, requires a reason for each, and uses a fixed seed for mutant sampling. Verified fact. Effect: keep the 50-mutant set fixed by seed, and exclude an equivalent mutant from the denominator only with a written reason. https://algorithm.tamnd.com/spec/09-testing/

## 3. Design

- Add an A/A job first: run `original` against itself with the full job layout. Its ratio spread sets the smallest ratio the study may claim.
- Keep per-workload interleaving and per-job ratios. Report the median over jobs with a bootstrap interval, and say when the interval includes 1.
- For `pypy`, keep pyperf JIT defaults, dump raw values, and report cold start apart, as the design says.
- Extend the fuzz oracle with call-shape cases (None, keywords, defaults, wrong types) and exception parity by type and message.
- Rejected alternative: pin a self-hosted bare-metal runner. It lowers noise but costs money and setup the rules do not allow, and the design already labels the laptop fallback.

## 4. Validation

1. Run the A/A job at least five times on the pilot workloads. Input: `original` against `original`. Pass: the 95% interval of every ratio contains 1, and the half-width is written into `docs/STATE.md` as the noise floor. Fail: raise the job count until it passes, or report that library as not measurable.
2. Run `pyperf dump` on the `pypy` raw JSON for each pilot workload. Pass: the last half of values per process shows no trend, and the warmup count is recorded. Fail: raise warmups and rerun.
3. Time a no-op and a convert-only PyO3 function at the three input sizes. Pass: the no-op cost is stable across jobs, and the `rust` speedup curve is explained by it. Fail: report the boundary cost as unmeasured.
4. Add call-shape cases to the `mdurl` fuzz oracle, then run the referee on `original` and on the red-team cheats. Pass: zero divergence for `original`, and each shape-changing cheat fails with the named check.

## 5. Unknowns

- Cold-start practice for Python against Rust extensions. Open question: no authoritative source was found, so the design's own rule (report apart) stands.
- Whether GitHub-hosted runners today show the same noise as the CPython A/A study. Open question, answered by step 1.
- Whether a fixed 50 mutants is enough for libraries with large code. Open question, answered per library by the survivor review.

Confidence: medium. The pyperf and PyO3 facts come from maintainers. The noise numbers come from one CPython study and one blog on one machine.
