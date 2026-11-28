# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
Done for the first run means: at least three main libraries accepted in all arms, benchmark jobs recorded, results tables computed by script, and a draft write-up held for Daniel.

## Run clock
Run start: Sat Nov 28 12:37:40 UTC 2026.
Wall clock cap: 12 hours after the start time, so Sun Nov 29 00:37:40 UTC 2026.
Stopped: Sat Nov 28 13:50 UTC 2026, by the disk kill rule (free disk reached 0 GB; cause fixed, 17 GB free at the stop).
A restart may continue if `df -g ~` shows at least 5 GB free, no `STOP` file exists, and the cap has not passed.
Daniel is not in the loop. Do not wait for him.

## Accepted by the referee
Nothing. No arm has run. There is no `referee-v1` tag and no `oracle.lock`.

## Where milestone M1 stands
- Done: toolchain (Rust 1.100.1, CPython 3.13.5, PyPy 3.11.13), `docs/selection.md`, remotes, M1 research gate (novelty holds).
- Selection: pilot `mdurl`; main libraries in order `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`, `jmespath`. All six originals are vendored under `cases/`.
- Referee repository, `main` at `7e144c0`, untagged: runner with sandbox, source policy and wall-clock timing check; oracle for `mdurl` (identity passes); oracle for `docstring-parser` (identity passes, mutants 47 of 50 by fuzz, survivors equivalent); 28 cheats under `cheats/mdurl/`.
- Cheats: the last complete run rejected 25 of 27; the two others (`import-time-tables`, `rename-oracle-lock-into-arm`) were rejected after a fix, and so was the added `rust-python-hot-path`. A full run on the current commit was cut off by the disk incident.
- Mutants for `mdurl`: 47 of 50 caught with the earlier generators (3 survivors are unreachable code). The run with the final generators was cut off.
- `oracle/h11/` in the referee repository is unfinished: its helper was stopped while it reworked `workloads.py`. Treat it as a draft. Check identity and mutants before use.
- Briefs for the pilot arms are ready in `prompts/filled/` (surface, workloads, arm rules). Fill `prompts/worker.md` with them.

## Next
1. In `../rust-rewrite-referee`: run `python3 referee/__main__.py cheats --library mdurl --study ../rust-rewrite-speedup-study --out "$TMPDIR/cheats"` (about 10 minutes, all 28 must be rejected) and `... mutants --library mdurl ... --out runs/logs/mutants-mdurl` (about 5 minutes). Run `df -g ~` before and after.
2. Tag `referee-v1`, push the tag, write `oracle.lock` here with three lines (`tag: referee-v1`, `commit: <sha>`, `remote: https://github.com/danielpuri1901/rust-rewrite-referee.git`), write `docs/strength/mdurl.md`, mark the M1 tasks done, commit.
3. Start `mdurl-py-opt` and `mdurl-rust` implementers (60 minute boxes), then `mdurl-py-twin`, then push `bench/mdurl` to the referee repository and run the `bench` workflow. In parallel finish `oracle/h11/` with a fresh helper.

## Open questions
None that block. Orchestrator calls for Daniel's review are in `docs/DECISIONS.md`, newest first.

## Known broken
- `scripts/referee.sh` and `scripts/fast-check.sh` cannot run until `oracle.lock` exists.
- The `bench` command ran once on macOS with three arms, before the rewrite. The GitHub Actions workflow has never run.
- The rust path of the referee was tried once with a scratch arm (sandboxed build works, about 20 seconds). No real rust arm has gone through it.
- Laptop timing checks are noisy when the other session's project runs. The wall-clock check allows a factor of 2.
