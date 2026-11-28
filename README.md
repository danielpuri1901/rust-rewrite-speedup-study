# rust-rewrite-speedup-study

How much of a Rust rewrite's speedup is Rust?

This study takes several pure-Python libraries and builds five versions of each: the original, the original on PyPy, an agent-optimized Python version, an agent-made Rust port, and a Python twin of the Rust design.
A separate referee checks every version against the original with the upstream tests and with differential fuzzing.
The timings then split the speedup into a design factor and a language factor.

Status: design and pre-registration are written. No results yet.

- Design: `docs/superpowers/specs/2026-11-28-rust-rewrite-speedup-design.md`
- Current state: `docs/STATE.md`
- Rules for agents: `AGENTS.md`
