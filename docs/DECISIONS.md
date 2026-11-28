# Decisions

Append-only, newest first. One entry per choice that a future session must not reopen by accident.
Entry format: `## [YYYY-MM-DD] title` then Decision, Why, Rejected.

## [2026-11-28] Program order: this study first, Colibri spike beside it, Rust std proofs queued
- Decision: this repository runs now. The Colibri expert-cache test runs as a spike in its own repository. The Rust standard library proofs start after this study's pilot passes.
- Why: each project needs its own referee proven first, the laptop has 8 GB of memory and about 15 GB of free disk, and the proofs project reuses this study's Rust toolchain. Orchestrator call by the program lead session.
- Rejected: all three at once on one laptop.

## [2026-11-28] A research gate at every milestone
- Decision: run the `researching-production-systems` skill at every milestone, once for novelty and once for the next phase's frontier practice, and write both reports to `docs/research/`.
- Why: Daniel's instruction: "Every time we reach a milestone, we should research this to make sure that no one's done it before", and also the frontier system and design.
- Rejected: one novelty check at the start only.

## [2026-11-28] Pass or fail comes only from code
- Decision: the referee's exit code and `verdict.json` decide. The red team finds failures, and code confirms them. No agent issues a pass.
- Why: Anthropic's harness work found that agents grade agent work generously, even as separate evaluators. Daniel's own rule is facts in code, judgment in the model.
- Rejected: an agent verifier that approves submissions.

## [2026-11-28] The referee runs locally with fresh seeds; timing runs in GitHub Actions
- Decision: the referee runs from its own tagged clone on this laptop, started only by the orchestrator, with seeds drawn fresh in each run. Result timings come from a GitHub Actions job in the referee repository.
- Why: it is the simplest setup that survives hours without Daniel, it needs no cross-repository credential, and fresh seeds leave nothing to read ahead. Orchestrator call.
- Rejected: a cross-repository CI referee (needs a token or a deploy key), and local Docker isolation (Daniel's rule: no local image builds, the disk filled on 2026-10-04).

## [2026-11-28] Five arms, with a Python twin of the Rust design
- Decision: arms are `original`, `pypy`, `py-opt`, `rust` and `py-twin`. The language factor is `py-twin` over `rust`.
- Why: `py-opt` and `rust` may choose different algorithms, so their ratio mixes design and language. arXiv 2610.07931 separates them with the same-algorithm control. Orchestrator call.
- Rejected: four arms with the language factor taken as `py-opt` over `rust`.

## [2026-11-28] Scope: CPU-bound pure-Python libraries chosen by a fixed rule
- Decision: libraries are chosen by the mechanical rule in the design, and the candidate table is committed before any arm runs.
- Why: a differential referee needs deterministic functions, and a fixed rule prevents picking libraries that flatter a result.
- Rejected: hand-picked famous libraries, and I/O-bound tools.

## [2026-11-28] Limits Daniel set for the autonomous run
- Decision: no model API ("just don't use any API"). CLIs and SDKs may be downloaded. AWS may be used up to 5 euros in total. Accounts may be created if needed, but none are needed, so none are created.
- Why: Daniel's messages of 2026-11-28, with him out of the loop for the run.
- Rejected: asking for approval per download during the run.

## [2026-11-28] Agents commit in this repository
- Decision: agents commit and push to the private remotes of this repository and the referee repository.
- Why: Daniel said "make a new folder and git repo and regularly commit" and "should all be autonomous now". This overrides the repo-memory hook line "Daniel commits" for these repositories.
- Rejected: handing commits to Daniel, who is not in the loop.
