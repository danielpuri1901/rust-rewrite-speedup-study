# Agent map for rust-rewrite-speedup-study

This repository measures where the speedup of a Python to Rust rewrite comes from.
For each chosen pure-Python library it builds five arms and times them under one referee.
The design is in `docs/superpowers/specs/2026-11-28-rust-rewrite-speedup-design.md`.
Read that design once, then read `docs/STATE.md` at the start of every session.

Daniel is not in the loop during a run.
Do not ask him questions.
Decide, record the decision in `docs/DECISIONS.md` as an orchestrator call, and continue.
On 2026-11-28 Daniel said agents commit in this repository ("regularly commit for whatever u do").
That overrides the repo-memory hook line "Daniel commits" here.

## Roles

- Orchestrator: the main session. It plans, briefs one implementer per task, runs the referee, merges, and writes `docs/` and `runs/attempts.jsonl`. It never edits code under `cases/`.
- Implementer: a fresh `implementer` subagent (`.claude/agents/implementer.md`). One task, one time box, its own worktree. It never edits `docs/`, `prompts/`, `oracle.lock`, `.claude/` or the referee repository.
- Referee: code in the separate repository `../rust-rewrite-referee`. Only its exit code and its `verdict.json` decide pass or fail. No agent may issue a pass.
- Red team: a fresh `red-team` subagent. It writes cheats that the referee must reject, and it hunts divergences. It never fixes code.

## Rules that never bend

1. Success is only a referee verdict with `"pass": true` for a named commit. Nothing printed in a session counts.
2. The referee repository is frozen at a tag (`referee-vN`) while implementers work. Changing what counts as correct needs an `oracle:` commit there and an entry in `docs/DECISIONS.md` here. During an unattended run the definition of correct does not change: the original library's behavior is the specification, bugs included.
3. An implementer in one arm never sees another arm's work. The one exception is `py-twin`, which reads the accepted `rust` arm by design. The orchestrator never copies an insight from one arm's report into another arm's brief.
4. Implementers work offline: no web search, no web fetch, no reading of any existing port of the library.
5. Every implementer commits its final state when it stops, even if checks are red: `wip(<task>): stop`.
6. After every attempt the orchestrator appends one row to `runs/attempts.jsonl` and commits it.
7. Plateau rule: two attempts on one task with no drop in failing referee checks force a strategy change, written in the attempt row. A third failure sets the task to `blocked`.
8. Kill rule: stop the run when the wall clock passes the cap in `docs/STATE.md`, when free disk drops below 5 GB, when a file named `STOP` exists at the repository root, or when usage limits block further work. Rewrite `docs/STATE.md` before stopping.
9. Never drop below 5 GB of free disk. Use one shared `CARGO_TARGET_DIR` per library and clean it after acceptance.
10. At most two implementers run at once. The machine has 8 GB of memory.
11. No pay-per-token model API and no API keys. All model work runs as subagents of this session. Daniel, 2026-11-28: "just don't use any API".
12. Nothing leaves the two private repositories without Daniel's word: no upstream issue, no pull request, no post, no public repository. Draft it, list it in `docs/HELD.md`, and continue.
13. No new accounts. At a login, signup, CAPTCHA or two-factor wall, skip that path and list it in `docs/HELD.md`.
14. AWS is a last resort with a hard cap of 5 euros for the whole program. Read the AWS rule in the design before any AWS call.
15. No local container image builds. Use `uv` environments.
16. Timing numbers from this laptop are development numbers. Results use the benchmark job in GitHub Actions, or the labelled fallback in the design.
17. Every download and install gets one line in `docs/MANIFEST.md`: what, source, size, why. Sources are Homebrew, PyPI, crates.io, the official Rust and Python distributions, and the upstream repository of a chosen library. Nothing else.
18. After a context summary, read this file and `docs/STATE.md` again before acting.

## Milestone research gate

At every milestone, before the next phase starts, run the `researching-production-systems` skill twice.
The first run checks novelty: has anyone published this result since the last check.
The second run checks frontier practice for the next phase: how strong teams do that step.
Write each report in the skill's exact output shape to `docs/research/YYYY-MM-DD-<milestone>-<topic>.md`.
If novelty is lost, write a decision that adjusts the question or stops the study.
Never continue silently.

## Commits

- Conventional Commits with a scope. Body: cause, change, proof.
- `wip(<task>): ...` implementer checkpoints on its task branch.
- `submit(<task>): ...` the commit the orchestrator sends to the referee.
- `main` receives one squashed commit per accepted task, with trailers `Task:`, `Arm:` and `Referee: pass <verdict id>`, and a tag `accepted/<task>`.
- `ledger: ...` and `state: ...` for orchestrator bookkeeping.
- Never add an AI or an agent as co-author.

## Where things live

- `docs/STATE.md` current state, rewritten.
- `docs/LEDGER.md` why work happened, append-only, newest first.
- `docs/DECISIONS.md` choices a later session must not reopen.
- `docs/HELD.md` actions that wait for Daniel.
- `docs/MANIFEST.md` every download and install.
- `docs/research/` milestone research reports.
- `docs/selection.md` the library candidate table, written before any arm runs.
- `TASKS.md` task queue.
- `runs/attempts.jsonl` one JSON row per attempt.
- `prompts/` briefs with `{{slots}}`.
- `cases/<library>/<arm>/` the work. Arms with code: `original`, `py-opt`, `rust`, `py-twin`. The `pypy` arm runs `original` on PyPy.
- `bench/manifests/` raw benchmark samples and their hashes.
- `oracle.lock` the referee tag and commit in use.

## Commands

- `scripts/fast-check.sh <library> <arm>` fast check for implementers, run from the root of a worktree. It runs the upstream tests and the public fuzz seeds against the working tree. A pass here is not an acceptance.
- `scripts/referee.sh <library> <arm> <commit>` full verdict, orchestrator only. It clones the referee at the tag in `oracle.lock`, draws fresh seeds, and copies `verdict.json` to `runs/verdicts/`.
- Cheats, mutants and the benchmark runner: see the `README.md` of the referee repository.
- `scripts/bench-library.sh <library> [runs] [ref]` laptop benchmark for one library: stages the arms from git and runs the referee's `bench` command. Run it only on a quiet machine.
- CI benchmark, the primary timing environment: `gh workflow run bench.yml -R danielpuri1901/rust-rewrite-referee --ref <referee tag> -f library=<library> -f study_ref=<study commit>`. Five jobs; download the artifacts into `bench/manifests/<library>/ci-<job>/` without `bench.log`.
- `python3 scripts/analyze.py` writes `docs/results/results.md` and `results.json` from `bench/manifests/` and `runs/attempts.jsonl`.
- Rust: `export PATH="/opt/homebrew/opt/rustup/bin:$PATH"` and `export CARGO_TARGET_DIR="$HOME/.cache/rust-rewrite-study/target/<library>"`.
- Python environments: `uv venv --python 3.13` and `uv pip install`. Never the system Python for arm code.

## Rules added during the run

- A `rust` arm is single-threaded: no `std::thread`, `rayon` or `tokio`. Parallel speed is not the language (M1 research gate).
- No arm keeps a cache of results keyed on the input across calls. The referee rejects a repeated call that is much faster than a fresh one.
- A pure arm keeps the original's layout: only the package folder changes. The referee copies that folder and runs no build script of an arm.
- Arm source follows the referee's source policy (imports, names and attributes that the original does not use are rejected). On `ERROR policy`, change the code.
- Temp files: every command that an agent starts deletes what it writes under `$TMPDIR`. Run `df -g ~` before and after any run of mutants, cheats or benchmarks. A helper never runs a private copy of the referee. (2026-11-28: leaked fuzz result files of about 90 MB each filled the disk and fired the kill rule.)
- Merge order: squash an accepted `py-opt` or `rust` arm to `main` only when the sibling arm of that library is accepted or blocked. `py-twin` starts after that merge. (M2 research gate.)
- Laptop benchmark runs: no implementer, compiler or referee run at the same time; three repeats, 60 seconds apart; a factor inside the `original-aa` band is "not distinguishable".
- Red-team sweep before acceptance: after an arm passes the referee and before it counts as accepted, a red-team sweep hunts divergences on declared types; its findings go into the generators first. (M3: 6 of 18 arms passed and were wrong.)
- The wall-clock check does not judge the `pypy` arm: one cold process measures JIT warm-up.
- In shell heredocs written by an agent, a `\uXXXX` escape may arrive already decoded. Build unusual characters with `chr()`.

<!-- repo-memory:start -->
## Repo memory
Start every session by reading `docs/STATE.md`, then the top of `docs/LEDGER.md`, then `git log --oneline -10`.
STATE.md is rewritten. LEDGER.md and DECISIONS.md are appended, newest first. This file stays a map, never state.
After a session that changed code, append a ledger entry and update STATE.md. A Stop hook checks.
<!-- repo-memory:end -->
