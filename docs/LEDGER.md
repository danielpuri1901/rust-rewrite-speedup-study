# Ledger

Append-only, newest first. One entry per session that changed code.
Entry format: `## [YYYY-MM-DD] type | title` then What, Why, Next.
Types: feat, fix, refactor, docs, infra, decision, backfill.
Git holds the what. This file holds the why.

## [2026-11-28] init | repository, rules, design and M0 research
- What: created the repository with `AGENTS.md`, the design with its pre-registration, the M0 research report, the task queue, the briefs in `prompts/`, and the `implementer` and `red-team` subagent definitions.
- Why: Daniel asked for a contrarian Rust project that runs for hours without him, with an orchestrator, implementers and a red team, and with a research check at every milestone. The documents carry the context, because the orchestrator session starts with none.
- Next: M1, starting with the toolchain manifest and `docs/selection.md`.
