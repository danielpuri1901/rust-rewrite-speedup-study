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
| h11 | main | laptop-fallback (fallback) | 3 | 3.03 [3.00, 3.04] | 0.25 [0.25, 0.25] | 9.21 [9.14, 9.22] | 2.07 [2.07, 2.07] | 1.65 [1.63, 1.65] | 0.95 [0.94, 0.95] | 1.00 to 1.00 |
| docstring-parser | main | laptop-fallback (fallback) | 3 | 3.63 [3.62, 3.64] | 0.59 [0.59, 0.59] | 5.85 [5.85, 5.86] | 2.81 [2.79, 2.83] | 1.55 [1.53, 1.56] | 0.83 [0.81, 0.85] | 0.99 to 1.01 |
| sortedcontainers | main | laptop-fallback (fallback) | 3 | 1.31 [1.31, 1.31] | 0.26 [0.26, 0.27] | 4.48 [4.47, 4.48] | 1.04 [1.03, 1.04] | 1.46 [1.45, 1.46] | 1.14 [1.12, 1.14] | 1.00 to 1.00 |
| hyperframe | main | laptop-fallback (fallback) | 3 | 1.39 [1.38, 1.40] | 0.52 [0.52, 0.52] | 2.67 [2.66, 2.69] | 1.48 [1.46, 1.49] | 5.37 [5.26, 5.48] | 1.15 [1.13, 1.18] | 0.99 to 1.01 |
| jmespath | main | laptop-fallback (fallback) | 3 | 6.45 [6.40, 6.49] | 0.91 [0.91, 0.92] | 7.28 [7.25, 7.30] | 2.57 [2.56, 2.59] | 2.37 [2.37, 2.41] | 1.08 [1.06, 1.09] | 0.99 to 1.01 |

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
| h11 | 1.60 | -1.99 | 3.20 | 2.2e-16 | 2.00 [2.00, 2.01] | no |
| docstring-parser | 1.86 | -0.76 | 2.55 | 2.2e-16 | 1.37 [1.37, 1.37] | no |
| sortedcontainers | 0.39 | -1.92 | 2.16 | 2.2e-16 | 5.53 [5.52, 5.56] | no |
| hyperframe | 0.48 | -0.95 | 1.42 | 2.2e-16 | 2.97 [2.96, 3.04] | no |
| jmespath | 2.69 | -0.13 | 2.86 | 2.2e-16 | 1.06 [1.06, 1.07] | no |

The language share is ln(language) / ln(total), as pre-registered. It is not meaningful where the design factor is below 1 or the total is not distinguishable from 1: it then exceeds 1 or divides by a number near 0.

## Factor against input size

| library | factor | S | M | L |
|---|---|---|---|---|
| mdurl | total | 12.07 | 15.17 | 19.60 |
| mdurl | stay | 2.04 | 5.99 | 10.47 |
| mdurl | design | 0.54 | 0.55 | 0.54 |
| mdurl | language | 24.42 | 31.84 | 38.12 |
| mdurl | runtime | 2.81 | 0.96 | 0.36 |
| h11 | total | 2.77 | 3.14 | 3.21 |
| h11 | stay | 1.74 | 2.20 | 2.37 |
| h11 | design | 0.26 | 0.25 | 0.24 |
| h11 | language | 9.84 | 9.17 | 8.68 |
| h11 | runtime | 1.87 | 1.80 | 1.37 |
| docstring-parser | total | 3.72 | 3.70 | 3.47 |
| docstring-parser | stay | 2.40 | 3.11 | 3.05 |
| docstring-parser | design | 0.69 | 0.55 | 0.55 |
| docstring-parser | language | 5.29 | 6.42 | 5.96 |
| docstring-parser | runtime | 1.88 | 1.49 | 1.36 |
| sortedcontainers | total | 1.22 | 1.33 | 1.40 |
| sortedcontainers | stay | 1.05 | 1.02 | 1.05 |
| sortedcontainers | design | 0.27 | 0.25 | 0.28 |
| sortedcontainers | language | 3.95 | 4.89 | 4.70 |
| sortedcontainers | runtime | 2.03 | 1.20 | 1.35 |
| hyperframe | total | 1.38 | 1.39 | 1.39 |
| hyperframe | stay | 1.48 | 1.49 | 1.49 |
| hyperframe | design | 0.52 | 0.52 | 0.52 |
| hyperframe | language | 2.67 | 2.68 | 2.66 |
| hyperframe | runtime | 5.51 | 5.09 | 5.51 |
| jmespath | total | 6.50 | 7.00 | 5.95 |
| jmespath | stay | 2.11 | 2.89 | 2.88 |
| jmespath | design | 0.87 | 0.92 | 0.95 |
| jmespath | language | 7.55 | 7.83 | 6.59 |
| jmespath | runtime | 2.42 | 2.26 | 2.52 |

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
| h11 | request_headers-S | 2.93 | 0.21 | 13.77 | 1.93 | 1.73 |
| h11 | request_headers-M | 4.06 | 0.17 | 24.80 | 2.77 | 1.28 |
| h11 | request_headers-L | 4.68 | 0.15 | 30.32 | 3.14 | 0.92 |
| h11 | chunked_body-S | 2.69 | 0.39 | 6.91 | 1.55 | 2.05 |
| h11 | chunked_body-M | 2.77 | 0.57 | 4.93 | 2.16 | 3.04 |
| h11 | chunked_body-L | 2.77 | 0.63 | 4.38 | 2.48 | 2.20 |
| h11 | pipelined-S | 2.68 | 0.23 | 11.49 | 1.78 | 1.86 |
| h11 | pipelined-M | 2.87 | 0.24 | 11.89 | 1.86 | 1.79 |
| h11 | pipelined-L | 2.78 | 0.23 | 11.73 | 1.84 | 1.51 |
| docstring-parser | google_parse-S | 3.98 | 0.67 | 5.88 | 2.10 | 1.67 |
| docstring-parser | google_parse-M | 3.48 | 0.44 | 7.95 | 2.57 | 1.17 |
| docstring-parser | google_parse-L | 3.16 | 0.44 | 7.24 | 2.53 | 1.03 |
| docstring-parser | numpydoc_parse-S | 4.94 | 0.67 | 7.36 | 2.59 | 1.89 |
| docstring-parser | numpydoc_parse-M | 5.21 | 0.57 | 9.10 | 3.80 | 1.48 |
| docstring-parser | numpydoc_parse-L | 4.90 | 0.57 | 8.57 | 3.77 | 1.44 |
| docstring-parser | rest_parse_compose-S | 2.85 | 0.74 | 3.86 | 2.59 | 2.12 |
| docstring-parser | rest_parse_compose-M | 3.05 | 0.71 | 4.33 | 3.22 | 2.07 |
| docstring-parser | rest_parse_compose-L | 2.92 | 0.72 | 4.01 | 3.08 | 1.85 |
| sortedcontainers | sortedlist_mixed-S | 1.31 | 0.19 | 6.98 | 1.03 | 2.14 |
| sortedcontainers | sortedlist_mixed-M | 1.70 | 0.20 | 8.42 | 1.01 | 1.85 |
| sortedcontainers | sortedlist_mixed-L | 1.91 | 0.24 | 7.79 | 1.09 | 2.38 |
| sortedcontainers | sorteddict_mixed-S | 1.33 | 0.29 | 4.60 | 1.03 | 2.99 |
| sortedcontainers | sorteddict_mixed-M | 1.35 | 0.24 | 5.67 | 1.02 | 2.00 |
| sortedcontainers | sorteddict_mixed-L | 1.35 | 0.25 | 5.45 | 1.04 | 2.03 |
| sortedcontainers | sortedset_algebra-S | 1.05 | 0.42 | 2.51 | 1.08 | 1.48 |
| sortedcontainers | sortedset_algebra-M | 1.08 | 0.34 | 3.16 | 1.01 | 0.69 |
| sortedcontainers | sortedset_algebra-L | 1.13 | 0.37 | 3.06 | 1.02 | 0.77 |
| hyperframe | parse_stream-S | 1.27 | 0.46 | 2.75 | 1.32 | 8.03 |
| hyperframe | parse_stream-M | 1.26 | 0.46 | 2.74 | 1.32 | 6.29 |
| hyperframe | parse_stream-L | 1.25 | 0.47 | 2.66 | 1.32 | 8.88 |
| hyperframe | serialize_mixed-S | 1.44 | 0.58 | 2.48 | 1.57 | 4.80 |
| hyperframe | serialize_mixed-M | 1.47 | 0.59 | 2.47 | 1.58 | 4.50 |
| hyperframe | serialize_mixed-L | 1.45 | 0.58 | 2.48 | 1.57 | 4.04 |
| hyperframe | roundtrip_data-S | 1.45 | 0.52 | 2.78 | 1.56 | 4.77 |
| hyperframe | roundtrip_data-M | 1.46 | 0.52 | 2.84 | 1.59 | 4.91 |
| hyperframe | roundtrip_data-L | 1.49 | 0.52 | 2.89 | 1.60 | 5.40 |
| jmespath | search_people-S | 7.52 | 0.83 | 9.08 | 1.70 | 2.61 |
| jmespath | search_people-M | 11.04 | 0.98 | 11.29 | 4.89 | 2.57 |
| jmespath | search_people-L | 11.08 | 0.99 | 11.09 | 5.64 | 2.97 |
| jmespath | compile_many-S | 4.63 | 0.77 | 6.02 | 1.55 | 2.03 |
| jmespath | compile_many-M | 4.38 | 0.77 | 5.68 | 1.55 | 1.82 |
| jmespath | compile_many-L | 3.33 | 0.79 | 4.24 | 1.46 | 2.02 |
| jmespath | reuse_compiled-S | 8.87 | 1.07 | 8.28 | 5.25 | 2.70 |
| jmespath | reuse_compiled-M | 9.09 | 1.08 | 8.39 | 5.37 | 2.62 |
| jmespath | reuse_compiled-L | 8.69 | 1.13 | 7.70 | 5.60 | 2.73 |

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
Median language share as pre-registered: 2.00 (meaningful in 0 of 5 libraries).
Geometric mean of the total factor: 2.65 [1.59, 4.41].
Geometric mean of the design factor: 0.45 [0.30, 0.69].
Geometric mean of the language factor: 5.42 [3.64, 7.66].
Geometric mean of the stay factor: 1.87 [1.34, 2.55].
Geometric mean of the runtime factor: 2.16 [1.53, 3.51].

| prediction | held |
|---|---|
| 1 median language share at least 0.7 | yes |
| 2 stay factor under 2 for most libraries | no |
| 3 PyPy beats py-opt on most libraries | no |
| 4 rust speedup at S under half of the speedup at L, for most libraries | no |

## Notes from the benchmark runs

- h11: pypy: in 4 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- docstring-parser: pypy: in 3 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- hyperframe: pypy: in 9 of 9 benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)
- jmespath: pypy search_people-L: output differs from the original under the timing harness
- jmespath: pypy search_people-M: output differs from the original under the timing harness
- jmespath: pypy search_people-S: output differs from the original under the timing harness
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
