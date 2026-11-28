# Manifest of downloads and installs

One line per download or install, written before it runs.
Allowed sources: Homebrew, PyPI, crates.io, the official Rust and Python distributions, and the upstream repository of a chosen library.
Daniel approved CLI and SDK downloads for this run on 2026-11-28.

| date | what | source | size | why |
|------|------|--------|------|-----|
| 2026-11-28 | `rustup` (toolchain manager) | Homebrew | about 10 MB | installs the Rust toolchain for the `rust` arms |
| 2026-11-28 | Rust stable toolchain, minimal profile (`rustc`, `cargo`, `rust-std`) | official Rust distribution through `rustup` | about 400 MB (estimate) | builds the `rust` arms |
| 2026-11-28 | CPython 3.13 | `uv python install` (python-build-standalone) | about 80 MB (estimate) | runtime for `original`, `py-opt`, `rust`, `py-twin` and the referee |
| 2026-11-28 | PyPy 3.11 | `uv python install` (official PyPy build) | about 150 MB (estimate) | runtime for the `pypy` arm |
| 2026-11-28 | `maturin`, `pytest`, `pyperf` and their dependencies | PyPI through `uv` | about 30 MB (estimate) | builds PyO3 wheels, runs upstream tests, times workloads |
| 2026-11-28 | `top-pypi-packages` download ranking (JSON) | `hugovk/top-pypi-packages` on GitHub, named by the design | about 1 MB | input to the library selection rule |
| 2026-11-28 | PyPI JSON metadata for ranked packages, and sdists of shortlisted candidates | PyPI | under 50 MB in total (estimate) | wheel tags, license, dependencies and line counts for the selection rule |
| 2026-11-28 | upstream repositories of the pilot and the five main libraries at their release tags: `executablebooks/mdurl`, `python-hyper/h11`, `rr-/docstring_parser`, `grantjenks/python-sortedcontainers`, `python-hyper/hyperframe`, `jmespath/jmespath.py` | GitHub, upstream repository of a chosen library | under 20 MB in total (estimate) | pinned `original` arms and upstream tests for the referee |
| 2026-11-28 | `flit_core`, `setuptools`, `hatchling` build backends as each library needs them | PyPI through `uv build` | under 5 MB | builds wheels of the originals and the pure-Python arms |
| 2026-11-28 | `pyo3` and its dependency crates, at the versions each `rust` arm locks in `Cargo.lock` | crates.io through `cargo` | about 30 MB of sources, build output in the shared target folder | PyO3 bindings for the `rust` arms |
| 2026-11-28 | `regex` 1.x and its dependency crates, locked in `cases/docstring-parser/rust/Cargo.lock` (line written after the download: the implementer added the crate during its attempt and named it in its report) | crates.io through `cargo` | about 5 MB of sources | patterns in the `docstring-parser` rust arm |
| 2026-11-28 | `maturin` in a tool environment per verdict and benchmark run, `pyperf`, `pytest` and `psutil` in per-run environments | PyPI through `uv` (cached after the first download) | covered by the earlier estimate | the referee builds rust arms and runs tests and timings in fresh environments |
