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
| M2-pilot-bench | M2 | benchmark workflow in the referee repository, one job for the pilot, manifest, first results row | running |
| M2-research | M2 | milestone research gate, then loop retro; rerun the pilot if the loop changed | done |
| M3-main | M3 | for each main library in order: referee files, strength report, arms, benchmark jobs | running |
| M3-research | M3 | milestone research gate before any write-up | todo |
| M4-analysis | M4 | analysis script that computes every table from `runs/attempts.jsonl` and `bench/manifests/` | todo |
| M4-writeup | M4 | draft post in `docs/writeup/`, predictions scored, list in `docs/HELD.md` | todo |
| h11-py-opt | M3 | `py-opt` arm of `h11`, 60 minute box | done |
| h11-rust | M3 | `rust` arm of `h11`, hybrid, 60 minute box | done |
| h11-py-twin | M3 | `py-twin` arm of `h11`, after both blind arms are final | running |
| docstring-parser-arms | M3 | three arms of `docstring-parser` | running |
| sortedcontainers-arms | M3 | three arms of `sortedcontainers` | todo |
| hyperframe-arms | M3 | oracle (helper running), then three arms | todo |
| jmespath-arms | M3 | oracle, then three arms | todo |
| bench-all | M3 | three quiet laptop benchmark runs per library with accepted arms | todo |
