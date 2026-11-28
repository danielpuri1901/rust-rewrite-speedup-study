# Ledger

Append-only, newest first. One entry per session that changed code.
Entry format: `## [YYYY-MM-DD] type | title` then What, Why, Next.
Types: feat, fix, refactor, docs, infra, decision, backfill.
Git holds the what. This file holds the why.

## [2026-11-28] infra | M1 in work: toolchain, selection, referee code, research gate
- What: installed Rust 1.100.1, CPython 3.13.5, PyPy 3.11.13, `maturin`, `pytest` and `pyperf`. Wrote `docs/selection.md` with 200 verdicts. Vendored the pilot `mdurl` and the five main originals. Wrote the referee runner (verdict, cheats, mutants, bench) and the `mdurl` oracle in the referee repository. Added `scripts/referee.sh`, `scripts/fast-check.sh` and `scripts/analyze.py`. Ran the M1 research gate.
- Why: the design wants the candidate table and a proven referee before any arm runs. The selection rule left ten points open, so they were fixed first and recorded as orchestrator calls. Mutants showed two generator gaps (surrogate boundaries, a repeated non-ASCII `exclude`), so the generators were widened before the tag. The research gate found that novelty holds and suggested a single-thread rule for Rust arms and an A/A copy of the original in each benchmark job; both were added because they are cheap and close real holes.
- Next: read the red-team report, fix any cheat that passes, tag `referee-v1`, write `oracle.lock`, then start `mdurl-py-opt` and `mdurl-rust`.

## [2026-11-28] init | repository, rules, design and M0 research
- What: created the repository with `AGENTS.md`, the design with its pre-registration, the M0 research report, the task queue, the briefs in `prompts/`, and the `implementer` and `red-team` subagent definitions.
- Why: Daniel asked for a contrarian Rust project that runs for hours without him, with an orchestrator, implementers and a red team, and with a research check at every milestone. The documents carry the context, because the orchestrator session starts with none.
- Next: M1, starting with the toolchain manifest and `docs/selection.md`.
