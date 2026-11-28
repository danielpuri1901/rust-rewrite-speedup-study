# Results

Written by `scripts/analyze.py`. Do not edit by hand.

Each cell is the median over benchmark jobs of a per-job ratio, with a bootstrap 95% interval over jobs when there are two or more.
A per-job ratio is the harmonic mean over the nine benchmarks (three workloads at three sizes) of the per-benchmark speedup.
The noise column is the original against a second copy of itself in the same job; a factor inside that band is not a result.

| library | role | environment | jobs | total | design | language | stay | runtime (PyPy) | noise | language share |
|---|---|---|---|---|---|---|---|---|---|---|
| mdurl | pilot | no benchmark | 0 | | | | | | | |
| h11 | main | no benchmark | 0 | | | | | | | |
| docstring-parser | main | no benchmark | 0 | | | | | | | |
| sortedcontainers | main | no benchmark | 0 | | | | | | | |
| hyperframe | main | no benchmark | 0 | | | | | | | |
| jmespath | main | no benchmark | 0 | | | | | | | |

## Speedup against input size

| library | arm | S | M | L |
|---|---|---|---|---|

## Summary over the main libraries

No main library has a full result yet.

## Attempts

| library | arm | attempts | minutes | accepted |
|---|---|---|---|---|
