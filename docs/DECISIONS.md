# Decisions

Append-only, newest first. One entry per choice that a future session must not reopen by accident.
Entry format: `## [YYYY-MM-DD] title` then Decision, Why, Rejected.

## [2026-11-29] CI benchmark rerun on `referee-v9`, at Daniel's word
- Decision: Daniel said "Yes, run CI" on 2026-11-29. The benchmark job in the referee repository runs on tag `referee-v9`: five jobs per library on `ubuntu-24.04`, pyperf in its default mode (not `--fast`), all arms of one library in one job, environment `github-actions`. The job checks out the public study repository at commit `f4702fcf66f0` and stages the arms there. The arm trees are the same as in the laptop runs for all six libraries. `scripts/analyze.py` already prefers `github-actions` manifests over the laptop fallback, so the CI runs become the primary result and the laptop runs stay as the labelled fallback.
- Why: the design names GitHub Actions as the primary timing environment with at least five jobs per library. The only blocker was credits, and standard runners are free since the repositories went public. `referee-v9` changes only the workflow file; no oracle, verdict or benchmark code changes, so every verdict under `referee-v7` stands.
- Rejected: committing the arms into a `submissions/` folder of the referee repository (copies arm code into the referee and can drift from the study), and more laptop runs (the design's primary environment was available for free).

## [2026-11-28] Orchestrator call: widen three oracles after the M3 red-team sweep, and give failing arms a second attempt
- Decision: the generators of `docstring-parser`, `sortedcontainers` and `hyperframe` get cases for the sweep's findings on declared argument types (`runs/redteam/<library>/`). Each change is an `oracle:` commit in the referee repository, and the tag is `referee-v6`. All nine arms of these libraries are judged again under `referee-v6`. An arm that fails gets a second attempt with the smallest diverging case in its brief (30 minute box). Second attempts stop at 20:45 UTC, because the benchmark block needs a quiet laptop and about three hours. An arm that is not fixed by then is benchmarked in its `referee-v4` form and reported as "accepted under v4, fails under v6" with its known divergences.
- Why: the original's behavior is the specification, so a divergence on a declared type is a wrong arm, not a change of what counts as correct. The sweep showed that 15 first-attempt passes overstated how close the arms are. The findings are edge inputs (lone surrogates, regex metacharacters in section titles, slice steps near the integer limit, pickling, unusual memoryviews) that the timed workloads do not touch, so the timing numbers are unlikely to move, but "accepted" should mean more than "passed a referee that the red team has already beaten".
- Rejected: reporting the findings without acting (leaves known-wrong arms as the benchmarked artifacts when there is time to fix them), and an open-ended fix loop (risks ending the run with no benchmark at all).
- Limits: a second attempt starts in a tree that holds the accepted sibling arm, so blindness between `rust` and `py-opt` rests on the brief for these attempts. The finding on `h11` uses an undeclared type and goes to `docs/HELD.md` only.

## [2026-11-28] Orchestrator call: hybrid rust arms for the main libraries (referee-v3)
- Decision: for `h11`, `docstring-parser` and `sortedcontainers` the Python layer of a `rust` arm may contain loops and real code, but it may hold at most 50% of the original's statement lines (411, 466 and 695 lines). `mdurl` keeps the strict rule (no loops, no `re`). The limit is set in each library's `surface.json` and is in the tag `referee-v3`, before any arm of these libraries started.
- Why: the upstream tests of these libraries import Python-level internals (`h11._readers`, `h11._state`, a metaclass for sentinels; `SortedList._lists`; the `Docstring` model classes). A wheel with no Python-level logic cannot pass those tests unmodified, and the design says the tests run unmodified. A statement share is a mechanical bound that still forces most of the code into Rust.
- Rejected: dropping the tests that touch internals (changes what counts as correct), and no limit at all (a rust arm could then be the original plus an empty extension, which the cheat `rust-python-hot-path` shows).
- For Daniel's review: 50% is a judgment call. The write-up must report, per library, how many statement lines stayed in Python.

## [2026-11-28] Orchestrator call: parity covers declared, exact argument types
- Decision: the referee compares behavior on the argument types that the signatures declare, as exact built-in types. Subclasses with overridden methods and undeclared types are out of scope. The red-team findings of that kind are listed in `docs/HELD.md` and reported as a limit.
- Why: this scope was written into the pilot's generators before any arm ran. Widening it after seeing which arm fails would change what counts as correct during an unattended run, which rule 2 forbids.
- Rejected: failing the accepted `mdurl` `rust` arm on subclass inputs.

## [2026-11-28] Orchestrator call: novelty is narrowed; the claim and three controls change
- Decision: the study claims only this: a multi-library, referee-checked, five-arm decomposition with fixed budgets and agent-built arms. It cites arXiv 2610.07931 and the post of 2026-11-22 at blog.coship.fyi/blog/fast-nothing as single-workload prior work for the idea of a same-design Python control. Three controls are added for M3. First, an accepted `py-opt` or `rust` arm is squashed to `main` only when its sibling arm of the same library is accepted or blocked, so that a retry never starts in a tree that holds the sibling. Second, every laptop benchmark manifest records the power source and the thermal state, and repeats are 60 seconds apart. Third, with fewer than five repeats the tables show the median and the range over repeats, not a bootstrap interval, and a factor inside the A/A band is reported as "not distinguishable".
- Why: the M2 research gate found the 2026-11-22 post, which the M1 check missed. `AGENTS.md` says never to continue silently when novelty changes. The controls come from the same gate's report on campaign practice and laptop timing.
- Rejected: stopping the study (the multi-library, refereed setting is still unpublished as far as two checks can tell), and cutting each worktree from a tree with only the original (the worktree tool cuts from `main`; the merge order gives the same isolation for sibling arms).
- Note on the pilot: `mdurl-py-opt` and `mdurl-rust` both started from a tree without the other arm, and each was merged after it finished, so the pilot arms were blind.

## [2026-11-28] Timing runs on the laptop: the GitHub Actions account has no credits
- Decision: all benchmark runs use the design's fallback. The referee's `bench` command runs on this laptop, three repeats per library, while no implementer, compiler or referee run is active. Every table labels these numbers as fallback. The workflow file stays in the referee repository for a later rerun.
- Why: Daniel, 2026-11-28, during the run: "I don't have enough credits for GitHub actions so you'll have to manually do it". The design already names this fallback.
- Rejected: AWS (last resort only, and the laptop fallback works), and waiting for credits.
- Limit: the laptop is an ARM machine with a second project running at times. The `original-aa` arm in each run shows the noise floor, and three repeats give a weaker interval than five CI jobs.

## [2026-11-28] Orchestrator call: the referee sandboxes arm code and applies a source policy
- Decision: every process that runs an arm sits in a macOS `sandbox-exec` profile. Pure arms are installed by copying their package folder, so no build script of an arm runs. Arm source must pass a static policy: imports limited to what the original imports plus a list of plain standard-library modules, and no access to the interpreter, the caller, the environment or a clock. The Python layer of a rust arm has no loops and no `re`. Timing is cross-checked by a wall clock outside the arm's process, on fresh inputs. A rust arm is single-threaded.
- Why: the red team's cheats showed that tests, fuzz and in-process timing cannot be trusted when the code under test runs in the measuring process with full file access. 13 of 27 cheats passed before these controls and none after.
- Rejected: an audit hook alone (a cheat disabled it), Docker isolation (no local image builds), and trusting numbers that the arm's own process writes.
- For Daniel's review: the policy narrows what `py-opt` may do (for example no `sys`, no `os`, unless the original uses them). This could cost `py-opt` an optimization that an expert would use. The write-up must say so.

## [2026-11-28] Orchestrator call: stop on the disk kill rule even though the cause was fixed in minutes
- Decision: when free disk reached 0 GB the orchestrator cleaned its own temp files, fixed the leak, wrote state and stopped the run, instead of carrying on.
- Why: rule 8 says to stop when free disk drops below 5 GB, and it is in the list of rules that never bend. A restart checks the kill rules again and may continue.
- Rejected: reading the rule as a state check that passes again once space is back.

## [2026-11-28] Orchestrator call: benchmark jobs read a snapshot branch in the referee repository
- Decision: for each library the orchestrator pushes a branch `bench/<library>` to the referee repository. It holds a copy of the accepted arms with the study commit of each. The benchmark workflow runs on that branch by `workflow_dispatch`.
- Why: both repositories are private, and a job in one cannot check out the other without a token or a deploy key, which an earlier decision rejected. The design names this as the upgrade path.
- Rejected: a personal access token as a repository secret, and making either repository public.

## [2026-11-28] Orchestrator call: verdicts run from a fresh clone of the tag
- Decision: `scripts/referee.sh` clones the referee from GitHub at the tag in `oracle.lock` into a temporary folder, checks that `HEAD` equals the locked commit, and runs the verdict from there. The sibling folder `../rust-rewrite-referee` is the development clone. Each new library adds a tag `referee-vN`. Oracle files of a library that already has implementers never change without an `oracle:` commit.
- Why: the referee for the next library is written while implementers of the current library work. A fresh clone of the tag is clean, sits on the tag and matches the remote by construction.
- Rejected: one clone for both development and verdicts, which is dirty whenever the next library is in work.

## [2026-11-28] Orchestrator call: shorter time boxes for the first run
- Decision: `py-opt` and `rust` get 60 minutes per attempt and `py-twin` gets 30 minutes, with at most 3 attempts each. Both blind arms keep the same budget.
- Why: the design says "at most" 90 and 45 minutes. With a 12 hour cap, one pilot and five main libraries, 90 minute boxes leave room for two libraries at best. The pilot shows whether 60 minutes is enough; if not, the box goes back to 90 and that change is written here.
- Rejected: 90 minute boxes with fewer libraries.

## [2026-11-28] Orchestrator call: how the selection rule was read
- Decision: the ten readings in `docs/selection.md`, section "How the rule was read". The main points: walk depth is ranks 1 to 200; lines are physical lines of non-test Python in the whole sdist; the pilot is removed before the main libraries are taken; main libraries are the first of each class in rank order, then seconds in rank order. Result: pilot `mdurl`; main libraries `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`, `jmespath`, in that order.
- Why: the rule in the design leaves these points open, and they had to be fixed before the table could be built. They were fixed before any arm ran.
- Rejected: subsetting a large library to fit the line limit, and a deeper walk with rule 3 judged by a script.
- For Daniel's review: `cachetools` (rank 127) was rejected under rule 3 because two of its caches read the clock by default and its decorators wrap user callables. With it accepted, it would be the data structures library and `sortedcontainers` would be the second of its class and still a main library in place of `jmespath`. `python-multipart` (rank 76) was rejected under rule 3 for its callback interface. `hpack` misses the line limit by 129 lines.

## [2026-11-28] Orchestrator call: the orchestrator vendors each `original` arm
- Decision: the orchestrator copies the upstream source and tests at the pinned commit into `cases/<library>/original/`, unchanged, with a `PINNED` file. The referee checks the git tree hash of that folder.
- Why: the rule "the orchestrator never edits code under `cases/`" is about arms that agents build. Nobody builds `original`.
- Rejected: a git submodule, which a worktree does not check out by default.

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
