# rust-rewrite-speedup-study

How much of a Rust rewrite's speedup is Rust?

This study takes several pure-Python libraries and builds five versions of each: the original, the original on PyPy, an agent-optimized Python version, an agent-made Rust port, and a Python twin of the Rust design.
A separate referee checks every version against the original with the upstream tests and with differential fuzzing.
The timings then split the speedup into a design factor and a language factor.

Status: the first run is done. The results are preliminary: one laptop, three runs per library.
On five main libraries the Rust ports are 1.3 to 6.5 times faster than the originals.
Every Python twin of the Rust design is slower than its original, so the whole gain is the language.

- Write-up: https://danielpuri.com/posts/rust-rewrite-speedup.html
- Results tables: `docs/results/results.md`
- Referee: https://github.com/danielpuri1901/rust-rewrite-referee
- Design: `docs/superpowers/specs/2026-11-28-rust-rewrite-speedup-design.md`
- Current state: `docs/STATE.md`
- Rules for agents: `AGENTS.md`
