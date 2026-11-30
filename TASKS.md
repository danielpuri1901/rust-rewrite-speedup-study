# Task queue

One line per task. Status is one of: todo, running, blocked, done.
The orchestrator adds per-library tasks under M2 and M3 once `docs/selection.md` exists.
Task ids for arms follow `<library>-<arm>`, for example `sortedcontainers-rust`.

| id | milestone | scope | status |
|----|-----------|-------|--------|
| M0 | M0 | novelty and frontier research, design, pre-registration | done |
| M1-toolchain | M1 | install Rust (rustup, minimal profile), CPython 3.13 and PyPy 3.11 through `uv`, and `maturin`, `pytest`, `pyperf` in project environments; one line each in `docs/MANIFEST.md` | done |
| M1-selection | M1 | build the candidate table from the top PyPI packages, apply the selection rule, write and commit `docs/selection.md` with the pilot and the main libraries in order | done |
| M1-remotes | M1 | create private GitHub repositories for this repository and for the referee, push both | done |
| M1-referee | M1 | referee v1 for the pilot library: frozen tests with hashes, `surface.json`, fuzz generators, parity rules, purity checks, fast mode, `verdict.json` | done |
| M1-strength | M1 | identity run, 50 mutants, red-team cheat suite; report oracle strength; tag `referee-v1`; write `oracle.lock` | done |
| M1-research | M1 | milestone research gate: novelty, and frontier practice for differential testing and benchmarking | done |
| M2-pilot-arms | M2 | pilot library: `py-opt` and `rust` in parallel, then `py-twin` | done |
| M2-pilot-bench | M2 | benchmark workflow in the referee repository, one job for the pilot, manifest, first results row | done |
| M2-research | M2 | milestone research gate, then loop retro; rerun the pilot if the loop changed | done |
| M3-main | M3 | for each main library in order: referee files, strength report, arms, benchmark jobs | done |
| M3-research | M3 | milestone research gate before any write-up | done |
| M4-analysis | M4 | analysis script that computes every table from `runs/attempts.jsonl` and `bench/manifests/` | done |
| M4-writeup | M4 | draft post in `docs/writeup/`, predictions scored, list in `docs/HELD.md` | done |
| h11-py-opt | M3 | `py-opt` arm of `h11`, 60 minute box | done |
| h11-rust | M3 | `rust` arm of `h11`, hybrid, 60 minute box | done |
| h11-py-twin | M3 | `py-twin` arm of `h11`, after both blind arms are final | done |
| docstring-parser-arms | M3 | three arms of `docstring-parser` | done |
| sortedcontainers-arms | M3 | three arms of `sortedcontainers` | done |
| hyperframe-arms | M3 | oracle (helper running), then three arms | done |
| jmespath-arms | M3 | oracle, then three arms | done |
| bench-all | M3 | three quiet laptop benchmark runs per library with accepted arms | done |
| followup-ci-bench | after review | rerun all benchmarks in GitHub Actions with five jobs per library; free since the referee repository went public on 2026-11-29 | done 2026-11-30 (`referee-v9` to `referee-v11`) |
| followup-sweeps | after review | red-team sweep of `jmespath` and `mdurl` on declared types; widen `jmespath` for recursion depth | todo |
| followup-scope | after review | Daniel decides: `str` subclasses in scope, the 50% hybrid rule, the source policy, `cachetools` | todo |
