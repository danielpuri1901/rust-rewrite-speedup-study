# Results

Written by `scripts/analyze.py`. Do not edit by hand.

A factor is a ratio of median times; above 1 means the second arm is faster.
Per run, a factor is the harmonic mean over nine benchmarks (three workloads at three sizes).
Each cell shows the median over runs and, in brackets, the range over runs (fewer than five runs) or a bootstrap 95% interval.
The noise band is the largest deviation of the original against a second copy of itself in any run of that library.
A factor whose range touches the band, or whose median is within 10% of 1, is not distinguishable. With three runs nothing here is a significance test.

## Factors per library

| library | role | environment | runs | total (original / rust) | design (original / py-twin) | language (py-twin / rust) | stay (original / py-opt) | runtime (original / PyPy) | noise band |
|---|---|---|---|---|---|---|---|---|---|
| mdurl | pilot | no benchmark | 0 | | | | | | |
| h11 | main | no benchmark | 0 | | | | | | |
| docstring-parser | main | no benchmark | 0 | | | | | | |
| sortedcontainers | main | no benchmark | 0 | | | | | | |
| hyperframe | main | no benchmark | 0 | | | | | | |
| jmespath | main | no benchmark | 0 | | | | | | |

## Verdict per factor

| library | total | design | language | stay | runtime |
|---|---|---|---|---|---|

## The decomposition in log2 units

log2(total) = log2(design) + log2(language). A negative design term means that the Rust design, written in Python, is slower than the original.
The language term is measured on the Rust arm's design only.

| library | log2 total | log2 design | log2 language | largest identity error | language share | share meaningful |
|---|---|---|---|---|---|---|

The language share is ln(language) / ln(total), as pre-registered. It is not meaningful where the design factor is below 1 or the total is not distinguishable from 1: it then exceeds 1 or divides by a number near 0.

## Factor against input size

| library | factor | S | M | L |
|---|---|---|---|---|

## Factor per benchmark (median over runs)

| library | benchmark | total | design | language | stay | runtime |
|---|---|---|---|---|---|---|

## Python left in the rust arms

Statement lines in the Python layer of each rust arm against the original (docstrings, comments and blank lines not counted).

| library | original | python layer of the rust arm | share |
|---|---|---|---|
| mdurl | 297 | 34 | 11% |
| h11 | 822 | 260 | 32% |
| docstring-parser | 933 | 416 | 45% |
| sortedcontainers | 1391 | 666 | 48% |
| hyperframe | 440 | 205 | 47% |
| jmespath | 977 | 341 | 35% |

## Summary over the main libraries

No main library has a full result yet.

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
| hyperframe | py-opt | 1 | 22 | no | a4c40403d698 | yes |
| hyperframe | py-twin | 1 | 14 | no | 504e6fabeee5 | yes |
| hyperframe | rust | 1 | 34 | no | 3c7695f65f49 | yes |
| jmespath | py-opt | 1 | 32 | yes | 53c3013bc872 | no |
| jmespath | py-twin | 1 | 18 | yes | 2b64bf5388cc | no |
| jmespath | rust | 1 | 31 | yes | cb3f17df0181 | no |
| mdurl | py-opt | 1 | 37 | yes | f4ada327b903 | no |
| mdurl | py-twin | 1 | 10 | yes | 33422be04367 | no |
| mdurl | rust | 1 | 35 | yes | 25981d44908e | no |
| sortedcontainers | py-opt | 1 | 23 | yes | 4e5af8a569c5 | no |
| sortedcontainers | py-twin | 1 | 9 | yes | 9f376b8d97f2 | no |
| sortedcontainers | rust | 2 | 42 | yes | 49e38aaa5ec7 | yes |
