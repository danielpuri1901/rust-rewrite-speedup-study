# Results

Written by `scripts/analyze.py`. Do not edit by hand.

A factor is a ratio of median times; above 1 means the second arm is faster.
Per run, a factor is the harmonic mean over nine benchmarks (three workloads at three sizes).
Each cell shows the median over runs and, in brackets, the range over runs (fewer than five runs) or a bootstrap 95% interval.
The noise band is the largest deviation of the original against a second copy of itself in any run of that library.
A factor whose range touches the band, or whose median is within 10% of 1, is not distinguishable. With three runs nothing here is a significance test.

PyPy cold is the original on PyPy against the original on CPython in one fresh process, every call on a new input, timed from outside; it includes JIT warm-up. The runtime column is pyperf's steady state.

## Factors per library

| library | role | environment | runs | total (original / rust) | design (original / py-twin) | language (py-twin / rust) | stay (original / py-opt) | runtime (original / PyPy, steady state) | PyPy cold | noise band |
|---|---|---|---|---|---|---|---|---|---|---|
| mdurl | pilot | laptop-fallback (fallback) | 3 | 14.94 [14.91, 15.10] | 0.54 [0.54, 0.54] | 30.37 [30.26, 30.55] | 4.00 [3.94, 4.08] | 0.71 [0.71, 0.71] | 0.66 [0.65, 0.66] | 0.99 to 1.01 |
| h11 | main | github-actions | 5 | 3.56 [3.27, 3.66] | 0.31 [0.29, 0.34] | 8.76 [8.57, 8.99] | 2.14 [2.08, 2.17] | 1.85 [1.69, 2.30] | 1.00 [0.96, 1.18] | 0.99 to 1.01 |
| docstring-parser | main | github-actions | 5 | 3.60 [3.52, 3.97] | 0.60 [0.56, 0.61] | 6.05 [5.60, 6.37] | 2.74 [2.70, 2.82] | 2.04 [1.84, 2.38] | 0.83 [0.77, 0.97] | 0.99 to 1.01 |
| sortedcontainers | main | github-actions | 5 | 1.20 [1.10, 1.24] | 0.28 [0.27, 0.29] | 3.92 [3.67, 4.20] | 1.04 [1.03, 1.06] | 1.73 [1.64, 1.81] | 1.27 [1.25, 1.32] | 0.97 to 1.03 |
| hyperframe | main | github-actions | 5 | 1.60 [1.41, 1.61] | 0.53 [0.52, 0.53] | 3.02 [2.70, 3.04] | 1.53 [1.47, 1.54] | 5.52 [5.49, 7.29] | 1.11 [1.08, 1.25] | 0.99 to 1.01 |
| jmespath | main | github-actions | 5 | 6.90 [6.39, 7.56] | 0.99 [0.97, 1.00] | 7.45 [6.70, 8.20] | 2.51 [2.51, 2.65] | 2.90 [2.65, 3.27] | 1.08 [1.05, 1.31] | 1.00 to 1.00 |

## Verdict per factor

| library | total | design | language | stay | runtime |
|---|---|---|---|---|---|
| mdurl | faster | slower | faster | faster | slower |
| h11 | faster | slower | faster | faster | faster |
| docstring-parser | faster | slower | faster | faster | faster |
| sortedcontainers | faster | slower | faster | not distinguishable | faster |
| hyperframe | faster | slower | faster | faster | faster |
| jmespath | faster | not distinguishable | faster | faster | faster |

## The decomposition in log2 units

log2(total) = log2(design) + log2(language). A negative design term means that the Rust design, written in Python, is slower than the original.
The language term is measured on the Rust arm's design only.

| library | log2 total | log2 design | log2 language | largest identity error | language share | share meaningful |
|---|---|---|---|---|---|---|
| mdurl | 3.90 | -0.89 | 4.92 | 2.2e-16 | 1.26 [1.26, 1.26] | no |
| h11 | 1.83 | -1.71 | 3.13 | 2.2e-16 | 1.73 [1.66, 1.84] | no |
| docstring-parser | 1.85 | -0.73 | 2.60 | 2.2e-16 | 1.36 [1.34, 1.43] | no |
| sortedcontainers | 0.26 | -1.85 | 1.97 | 2.2e-16 | 7.67 [6.44, 14.08] | no |
| hyperframe | 0.68 | -0.92 | 1.59 | 3.3e-16 | 2.36 [2.32, 2.87] | no |
| jmespath | 2.79 | -0.02 | 2.90 | 2.2e-16 | 1.04 [1.03, 1.04] | no |

The language share is ln(language) / ln(total), as pre-registered. It is not meaningful where the design factor is below 1 or the total is not distinguishable from 1: it then exceeds 1 or divides by a number near 0.

## Factor against input size

| library | factor | S | M | L |
|---|---|---|---|---|
| mdurl | total | 12.07 | 15.17 | 19.60 |
| mdurl | stay | 2.04 | 5.99 | 10.47 |
| mdurl | design | 0.54 | 0.55 | 0.54 |
| mdurl | language | 24.42 | 31.84 | 38.12 |
| mdurl | runtime | 2.81 | 0.96 | 0.36 |
| h11 | total | 3.37 | 3.66 | 3.65 |
| h11 | stay | 1.78 | 2.25 | 2.53 |
| h11 | design | 0.34 | 0.30 | 0.29 |
| h11 | language | 9.12 | 8.93 | 8.62 |
| h11 | runtime | 2.64 | 2.06 | 1.41 |
| docstring-parser | total | 4.26 | 3.41 | 3.39 |
| docstring-parser | stay | 2.26 | 3.09 | 3.06 |
| docstring-parser | design | 0.74 | 0.56 | 0.55 |
| docstring-parser | language | 6.01 | 6.10 | 5.89 |
| docstring-parser | runtime | 2.92 | 2.06 | 1.70 |
| sortedcontainers | total | 1.14 | 1.20 | 1.23 |
| sortedcontainers | stay | 1.06 | 1.02 | 1.03 |
| sortedcontainers | design | 0.28 | 0.27 | 0.28 |
| sortedcontainers | language | 3.66 | 4.31 | 3.95 |
| sortedcontainers | runtime | 2.43 | 1.39 | 1.58 |
| hyperframe | total | 1.60 | 1.62 | 1.58 |
| hyperframe | stay | 1.52 | 1.53 | 1.52 |
| hyperframe | design | 0.53 | 0.53 | 0.53 |
| hyperframe | language | 3.01 | 3.05 | 2.97 |
| hyperframe | runtime | 5.78 | 5.47 | 5.46 |
| jmespath | total | 7.11 | 8.06 | 5.86 |
| jmespath | stay | 2.07 | 2.88 | 2.77 |
| jmespath | design | 0.94 | 1.01 | 1.01 |
| jmespath | language | 7.82 | 8.45 | 6.39 |
| jmespath | runtime | 2.92 | 3.17 | 2.58 |

## Factor per benchmark (median over runs)

| library | benchmark | total | design | language | stay | runtime |
|---|---|---|---|---|---|---|
| mdurl | encode-S | 33.23 | 1.03 | 31.85 | 4.28 | 3.56 |
| mdurl | encode-M | 53.25 | 1.14 | 46.70 | 10.90 | 3.01 |
| mdurl | encode-L | 65.53 | 1.31 | 50.35 | 15.29 | 0.25 |
| mdurl | decode-S | 20.53 | 0.89 | 23.37 | 1.55 | 1.82 |
| mdurl | decode-M | 28.96 | 0.88 | 32.92 | 6.31 | 1.62 |
| mdurl | decode-L | 28.06 | 0.88 | 32.09 | 8.81 | 1.34 |
| mdurl | parse_format-S | 5.87 | 0.28 | 20.65 | 1.69 | 4.02 |
| mdurl | parse_format-M | 6.96 | 0.29 | 23.81 | 3.98 | 0.48 |
| mdurl | parse_format-L | 9.79 | 0.27 | 35.97 | 9.27 | 0.27 |
| h11 | request_headers-S | 3.57 | 0.28 | 12.83 | 2.04 | 2.21 |
| h11 | request_headers-M | 4.86 | 0.19 | 24.54 | 2.96 | 1.27 |
| h11 | request_headers-L | 4.99 | 0.18 | 26.80 | 3.85 | 0.82 |
| h11 | chunked_body-S | 3.31 | 0.52 | 6.45 | 1.54 | 3.30 |
| h11 | chunked_body-M | 3.08 | 0.62 | 4.89 | 2.21 | 3.65 |
| h11 | chunked_body-L | 2.94 | 0.67 | 4.51 | 2.59 | 2.70 |
| h11 | pipelined-S | 3.23 | 0.31 | 10.41 | 1.82 | 2.64 |
| h11 | pipelined-M | 3.37 | 0.31 | 10.91 | 1.87 | 2.44 |
| h11 | pipelined-L | 3.47 | 0.31 | 11.23 | 1.88 | 1.87 |
| docstring-parser | google_parse-S | 4.98 | 0.74 | 7.03 | 2.12 | 2.70 |
| docstring-parser | google_parse-M | 3.20 | 0.44 | 7.62 | 2.54 | 1.74 |
| docstring-parser | google_parse-L | 3.23 | 0.43 | 7.52 | 2.53 | 1.40 |
| docstring-parser | numpydoc_parse-S | 4.90 | 0.71 | 7.01 | 2.24 | 2.85 |
| docstring-parser | numpydoc_parse-M | 4.66 | 0.59 | 8.30 | 3.73 | 1.90 |
| docstring-parser | numpydoc_parse-L | 4.46 | 0.57 | 7.93 | 3.83 | 1.62 |
| docstring-parser | rest_parse_compose-S | 3.35 | 0.76 | 4.60 | 2.46 | 3.26 |
| docstring-parser | rest_parse_compose-M | 2.88 | 0.71 | 4.16 | 3.23 | 2.81 |
| docstring-parser | rest_parse_compose-L | 2.90 | 0.71 | 4.00 | 3.07 | 2.26 |
| sortedcontainers | sortedlist_mixed-S | 1.23 | 0.20 | 6.17 | 1.05 | 2.49 |
| sortedcontainers | sortedlist_mixed-M | 1.48 | 0.21 | 7.01 | 1.03 | 2.13 |
| sortedcontainers | sortedlist_mixed-L | 1.56 | 0.25 | 6.17 | 1.03 | 2.80 |
| sortedcontainers | sorteddict_mixed-S | 1.30 | 0.32 | 4.22 | 1.04 | 3.88 |
| sortedcontainers | sorteddict_mixed-M | 1.29 | 0.25 | 5.23 | 1.01 | 2.41 |
| sortedcontainers | sorteddict_mixed-L | 1.23 | 0.26 | 4.80 | 1.02 | 2.49 |
| sortedcontainers | sortedset_algebra-S | 0.98 | 0.40 | 2.45 | 1.10 | 1.77 |
| sortedcontainers | sortedset_algebra-M | 0.94 | 0.37 | 2.78 | 1.01 | 0.79 |
| sortedcontainers | sortedset_algebra-L | 1.00 | 0.35 | 2.69 | 1.01 | 0.86 |
| hyperframe | parse_stream-S | 1.46 | 0.47 | 3.08 | 1.35 | 8.42 |
| hyperframe | parse_stream-M | 1.48 | 0.48 | 3.08 | 1.35 | 7.67 |
| hyperframe | parse_stream-L | 1.44 | 0.48 | 3.04 | 1.34 | 8.20 |
| hyperframe | serialize_mixed-S | 1.60 | 0.59 | 2.74 | 1.62 | 4.92 |
| hyperframe | serialize_mixed-M | 1.61 | 0.59 | 2.80 | 1.63 | 4.41 |
| hyperframe | serialize_mixed-L | 1.56 | 0.59 | 2.70 | 1.63 | 4.43 |
| hyperframe | roundtrip_data-S | 1.76 | 0.54 | 3.25 | 1.64 | 5.38 |
| hyperframe | roundtrip_data-M | 1.76 | 0.54 | 3.28 | 1.64 | 5.36 |
| hyperframe | roundtrip_data-L | 1.75 | 0.55 | 3.20 | 1.64 | 5.02 |
| jmespath | search_people-S | 7.22 | 0.90 | 7.98 | 1.68 | 2.98 |
| jmespath | search_people-M | 13.10 | 1.13 | 11.51 | 5.12 | 3.43 |
| jmespath | search_people-L | 13.15 | 1.14 | 11.47 | 6.05 | 3.66 |
| jmespath | compile_many-S | 5.02 | 0.76 | 6.57 | 1.55 | 2.58 |
| jmespath | compile_many-M | 4.68 | 0.78 | 5.98 | 1.57 | 3.34 |
| jmespath | compile_many-L | 2.87 | 0.80 | 3.61 | 1.42 | 1.90 |
| jmespath | reuse_compiled-S | 11.99 | 1.28 | 9.37 | 4.75 | 3.24 |
| jmespath | reuse_compiled-M | 12.08 | 1.23 | 9.85 | 4.86 | 2.94 |
| jmespath | reuse_compiled-L | 11.60 | 1.21 | 9.68 | 4.60 | 2.72 |

## Python left in the rust arms

Statement lines in the Python layer of each rust arm against the original (docstrings, comments and blank lines not counted).

| library | original | python layer of the rust arm | share |
|---|---|---|---|
| mdurl | 297 | 34 | 11% |
| h11 | 822 | 260 | 32% |
| docstring-parser | 933 | 416 | 45% |
| sortedcontainers | 1391 | 666 | 48% |
| hyperframe | 440 | 211 | 48% |
| jmespath | 977 | 341 | 35% |

## Summary over the main libraries

Main libraries with a full result: 5.
Median language share as pre-registered: 1.73 (meaningful in 0 of 5 libraries).
Geometric mean of the total factor: 2.79 [1.58, 4.66].
Geometric mean of the design factor: 0.48 [0.33, 0.71].
Geometric mean of the language factor: 5.42 [3.81, 7.62].
Geometric mean of the stay factor: 1.88 [1.34, 2.52].
Geometric mean of the runtime factor: 2.54 [1.84, 3.85].

| prediction | held |
|---|---|
| 1 median language share at least 0.7 | yes |
| 2 stay factor under 2 for most libraries | no |
| 3 PyPy beats py-opt on most libraries | yes |
| 4 rust speedup at S under half of the speedup at L, for most libraries | no |

## Notes from the benchmark runs

- h11: pypy chunked_body-M: the timed loop is much faster than a wall-clock run on fresh inputs
- h11: pypy chunked_body-S: the timed loop is much faster than a wall-clock run on fresh inputs
- h11: pypy pipelined-M: the timed loop is much faster than a wall-clock run on fresh inputs
- h11: pypy pipelined-S: the timed loop is much faster than a wall-clock run on fresh inputs
- h11: pypy request_headers-S: the timed loop is much faster than a wall-clock run on fresh inputs
- h11: pypy: in 4 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- docstring-parser: pypy google_parse-M: the timed loop is much faster than a wall-clock run on fresh inputs
- docstring-parser: pypy google_parse-S: the timed loop is much faster than a wall-clock run on fresh inputs
- docstring-parser: pypy numpydoc_parse-S: the timed loop is much faster than a wall-clock run on fresh inputs
- docstring-parser: pypy rest_parse_compose-M: the timed loop is much faster than a wall-clock run on fresh inputs
- docstring-parser: pypy rest_parse_compose-S: the timed loop is much faster than a wall-clock run on fresh inputs
- docstring-parser: pypy: in 3 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- sortedcontainers: pypy sorteddict_mixed-S: the timed loop is much faster than a wall-clock run on fresh inputs
- sortedcontainers: pypy sortedlist_mixed-S: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy parse_stream-L: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy parse_stream-M: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy parse_stream-S: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy roundtrip_data-L: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy roundtrip_data-M: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy roundtrip_data-S: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy serialize_mixed-L: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy serialize_mixed-M: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy serialize_mixed-S: the timed loop is much faster than a wall-clock run on fresh inputs
- hyperframe: pypy: in 9 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- jmespath: pypy compile_many-L: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy compile_many-M: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy compile_many-S: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy reuse_compiled-S: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy search_people-L: output differs from the original under the timing harness
- jmespath: pypy search_people-L: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy search_people-M: output differs from the original under the timing harness
- jmespath: pypy search_people-M: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy search_people-S: output differs from the original under the timing harness
- jmespath: pypy search_people-S: the timed loop is much faster than a wall-clock run on fresh inputs
- jmespath: pypy: in 4 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- jmespath: pypy: in 6 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)

## Attempts

Accepted means: the last verdict on the arm passed. The last column says whether the first accepted commit failed when the oracle was widened after the red-team sweep.

| library | arm | attempts | minutes | accepted | last verdict | first commit failed the wider oracle |
|---|---|---|---|---|---|---|
| docstring-parser | py-opt | 1 | 37 | yes | 1f7917353c2f | no |
| docstring-parser | py-twin | 2 | 13 | yes | 4cea28696f50 | yes |
| docstring-parser | rust | 2 | 58 | yes | 9cd11bca70b1 | yes |
| h11 | py-opt | 1 | 37 | yes | fe32d5199050 | no |
| h11 | py-twin | 1 | 9 | yes | 5423f14e5ae8 | no |
| h11 | rust | 1 | 36 | yes | 2ed86fd652d6 | no |
| hyperframe | py-opt | 2 | 28 | yes | b89663ada102 | yes |
| hyperframe | py-twin | 2 | 22 | yes | a75b215a6cee | yes |
| hyperframe | rust | 2 | 48 | yes | 3fe673805df7 | yes |
| jmespath | py-opt | 1 | 32 | yes | 53c3013bc872 | no |
| jmespath | py-twin | 1 | 18 | yes | 2b64bf5388cc | no |
| jmespath | rust | 1 | 31 | yes | cb3f17df0181 | no |
| mdurl | py-opt | 1 | 37 | yes | f4ada327b903 | no |
| mdurl | py-twin | 1 | 10 | yes | 33422be04367 | no |
| mdurl | rust | 1 | 35 | yes | 25981d44908e | no |
| sortedcontainers | py-opt | 1 | 23 | yes | 4e5af8a569c5 | no |
| sortedcontainers | py-twin | 1 | 9 | yes | 9f376b8d97f2 | no |
| sortedcontainers | rust | 2 | 42 | yes | 49e38aaa5ec7 | yes |
