# Ledger

Append-only, newest first. One entry per session that changed code.
Entry format: `## [YYYY-MM-DD] type | title` then What, Why, Next.
Types: feat, fix, refactor, docs, infra, decision, backfill.
Git holds the what. This file holds the why.

## [2026-11-30] feat | CI benchmark rerun complete; the post carries the CI numbers
- What: mdurl passed five CI jobs on `referee-v11`, so all six libraries have five `github-actions` runs and `docs/results/results.md` reports CI as the primary environment. The post on danielpuri.com now shows the CI numbers, an "Updated" date and a CI status line instead of "Preliminary". The write-up draft keeps its laptop numbers under a header that points to the CI result.
- Why: the `referee-v10` fix for mdurl rested on a wrong hypothesis (a fixed cost per process); the check still flagged `original-aa` with 2000 calls. Two diagnostic runs on the runners (46330110891, 46336615928, on a throwaway branch since deleted) found the cause: a wall-style process paid 64 minor page faults per call (134 us) against 0.1 faults (64 us, equal to the pyperf loop) with fixed glibc mmap and trim thresholds. Each call allocates two temporaries of about 128 KB, at glibc's default mmap threshold. Repeating input objects (within 10%) and CPython 3.13.18 against 3.13.5 made no difference. The same runs showed why the pilot's total halves in CI: the original's scan for about 20 characters takes 13 to 21 us on the runners against 203 us on the laptop. `referee-v11` pins the thresholds for wall-clock subprocesses only; pyperf workers and every verdict are unchanged.
- Next: nothing running. Daniel's review of `docs/HELD.md`; the sweeps of `jmespath` and `mdurl`.

## [2026-11-29] infra | CI benchmark rerun: five libraries done, mdurl rerun in progress
- What: the referee's benchmark job ran for the first time (tag `referee-v9`): five jobs per library on `ubuntu-24.04`, pyperf default mode, arms staged from the public study repository at `f4702fcf66f0`. h11, docstring-parser, sortedcontainers, hyperframe and jmespath passed all 25 jobs with no problems; their manifests are in `bench/manifests/<library>/ci-<job>/`. All five mdurl jobs failed the wall-clock check on `parse_format-L`, for `original-aa` too, which is the original itself. Cause: mdurl's wall-clock counts are per size and were sized for encode and decode; `parse_format` costs about 10 times more per call, so its wall-clock run lasted 38 ms on the laptop and 8.5 ms on the runner, and a fixed extra time of about 20 ms per runner process doubled the per-call time of fast arms. Fix in `referee-v10` (an `oracle:` commit): a per-benchmark count override, `parse_format` M and L now run about half a second like every other benchmark. mdurl was dispatched again on `referee-v10`.
- Why: Daniel said "Yes, run CI". The design names GitHub Actions as the primary timing environment, and standard runners are free since the repositories went public. `scripts/analyze.py` already prefers `github-actions` manifests, so the five libraries now report CI numbers. First CI numbers: rust 1.20 to 6.90 on the main libraries, every twin at or below 1 (jmespath 0.99, not distinguishable), PyPy ahead of the optimized Python on three of five libraries instead of two.
- Next: mdurl CI manifests, `python3 scripts/analyze.py`, then update the write-up, the post (drop "preliminary" if the numbers hold) and STATE.

## [2026-11-29] docs | both repositories public at Daniel's request, linked from the post
- What: the study and referee repositories are public on GitHub. The post on danielpuri.com links both instead of saying the code is private. Both READMEs were brought up to date first: the study README had said "no results yet", and the referee README named `referee-v4`.
- Why: Daniel asked in chat ("public repo it should be public on my website"). Before the switch, a scan of the full history of both repositories found no secrets, no home-folder paths and no email other than Daniel's. The benchmark workflow is manual only and has read-only permissions, so going public starts nothing.
- Next: the CI rerun with five jobs per library is now free, because standard GitHub runners cost nothing in public repositories. It still waits for Daniel's word.

## [2026-11-29] docs | write-up published on danielpuri.com at Daniel's request
- What: a web version of the write-up is `posts/rust-rewrite-speedup.html` in the `danielpuri.com` repository (commit `bac8d8c`), linked from the home page. Every number comes from `docs/results/results.md`.
- Why: Daniel asked for it in chat. The web version follows the site's writing guide (first person, plain words, tables), is marked preliminary, and keeps first person only for what Daniel did himself: setting up the loop and lacking CI credits. Calls the planning agent made alone are named as such under Limits. A fact check against the run record fixed four errors in the first web draft before it went live.
- Next: Daniel's review of the remaining items in `docs/HELD.md`.

## [2026-11-28] feat | M4 done: results for six libraries and a draft write-up, held for Daniel
- What: the benchmark block ended at 22:22 UTC with 18 runs (three per library, six arms each). `docs/results/results.md` holds every table. The draft is `docs/writeup/2026-11-28-where-the-speedup-comes-from.md`. `docs/HELD.md` lists the write-up, the orchestrator calls and four scope or gap items. The referee has a tag `referee-v8` with one change to the benchmark command.
- Why, in numbers from the results file: on the five main libraries the rust arms are 1.31 to 6.45 times faster than the originals (geometric mean 2.65), the optimized Python arms 1.04 to 2.81 times (1.87), and PyPy 1.46 to 5.37 times at steady state (2.16) and about level in a cold process. Every twin is slower than its original (design factor 0.25 to 0.91), so the language factor (2.67 to 9.21) is larger than the total. Predictions 2, 3 and 4 failed; prediction 1 holds by its formula and is not meaningful. The noise band was within 1% in every library. In four libraries the wall-clock check flagged the `pypy` arm; that is JIT warm-up in one cold process, so the analysis and `referee-v8` record it as a note.
- What the loop taught, for the next run: a red-team sweep belongs before acceptance, not after it; a mutation score says little about generator coverage; exact parity on Python-level objects is what keeps these ports hybrid and their totals small.
- Next: Daniel's review of `docs/HELD.md`. Then a CI rerun of the benchmarks with five jobs per library, a sweep of `jmespath` and `mdurl` on declared types, and the open scope questions.

## [2026-11-28] infra | benchmark block in progress; raw files appear under bench/manifests/ as it runs
- What: the block writes pyperf results and facts files into `bench/manifests/<library>/laptop-<n>/raw/` while it runs, and the manifest of a run at its end. One commit already holds partial raw files of the first `mdurl` run; the commit after the block replaces them with the complete set.
- Why: the working tree changes for about two hours without any agent editing it. A folder without `manifest.json` is a run that has not finished, not a result.
- Next: no commit of `bench/` until the block prints `BENCH BLOCK DONE`; then analysis and write-up.

## [2026-11-28] feat | all 18 arms pass referee-v7; benchmark block started
- What: `hyperframe-py-twin` attempt 2 passed `referee-v7` (verdict `a75b215a6cee`, 8 minutes). Every arm of the pilot and of the five main libraries now passes the current referee: 18 arms, of which 6 needed a second attempt after the oracles were widened. The benchmark block started at 19:33 UTC with no implementer running: three runs per library through `scripts/bench-library.sh`, in the order `mdurl`, `h11`, `docstring-parser`, `sortedcontainers`, `hyperframe`, `jmespath`.
- Why: the second attempts finished 75 minutes before the hard stop, so no arm had to be benchmarked in a form that fails the wider oracle. The benchmarked trees are the ones on `main` at commit `a413cac`; each manifest records the tree hash of every arm.
- Next: when the block ends, `python3 scripts/analyze.py`, check every manifest for problems and notes, then the write-up in `docs/writeup/`, `docs/HELD.md`, the final state.

## [2026-11-28] fix | hyperframe rust and py-opt fixed on attempt 2; the last twin is in work
- What: `hyperframe-py-opt` attempt 2 passed `referee-v7` (verdict `b89663ada102`, 6 minutes) and `hyperframe-rust` attempt 2 passed (verdict `3fe673805df7`, 14 minutes). Both replaced their arms on `main`. `hyperframe-py-twin` attempt 2 started at 19:23 UTC; it is the only arm that does not pass the current referee. `scripts/bench-library.sh` stages the arms of one library from `main` and runs the benchmark three times.
- Why: the rust fix removed the extension base classes, so the class hierarchy and pickling are the original's again, and it limits the Rust fast path to contiguous byte buffers. The implementer measured 1.27 to 1.5 times after the fix, against 1.4 to 1.6 before: parity cost a little speed. The `py-opt` fix limits one `struct` shortcut to buffers where it is valid.
- Next: verdict for the twin, then the benchmark block for all six libraries with no implementer running, `python3 scripts/analyze.py`, and the write-up.

## [2026-11-28] feat | jmespath complete; docstring-parser passes the wider oracle in all arms
- What: the referee passed `jmespath-py-twin` (verdict `2b64bf5388cc`, 18 minutes), so all five main libraries have three arms. `docstring-parser-py-twin` attempt 2 passed `referee-v7` (verdict `4cea28696f50`, 4 minutes). `docstring-parser` and `sortedcontainers` now pass the wider oracle in all arms. `hyperframe-rust` attempt 2 (started 19:04 UTC) and `hyperframe-py-opt` attempt 2 (started 19:11 UTC) are running.
- Why: the twin's second attempt was a copy job plus new counterparts for the changed Rust functions, which is what the twin arm is for. The `jmespath` twin's implementer found that the rust arm's model of the recursion limit depends on the caller's depth; that is in `docs/HELD.md`, because the `jmespath` oracle was not widened in this run.
- Next: verdicts for the two `hyperframe` second attempts, then the `hyperframe` twin's second attempt. Hard stop 20:45 UTC, then the benchmark block.

## [2026-11-28] fix | docstring-parser rust arm fixed on attempt 2; hyperframe rust attempt 2 started
- What: `docstring-parser-rust` attempt 2 passed `referee-v7` (verdict `9cd11bca70b1`, 19 minutes, 0 hard on 18,000 cases) and replaced the arm on `main`. Its Python layer grew from 357 to about 416 statement lines (limit 466). `hyperframe-rust` attempt 2 started at 19:04 UTC (40 minute box).
- Why: the fix shows what exact parity costs a port. Lone surrogates are mapped to a private-use block at the boundary. Where a parser has custom titles that are not plain words, or its sections dict was edited, Python runs the original's compiled pattern and Rust only builds the result objects. The common case stays in Rust.
- Next: `docstring-parser-py-twin` attempt 2 (it must mirror the fixed rust arm) and `hyperframe-py-opt` attempt 2 as soon as a slot is free; `hyperframe-py-twin` attempt 2 after the rust fix. Hard stop 20:45 UTC.

## [2026-11-28] fix | docstring-parser judged again: py-opt passes, rust and py-twin fail
- What: under `referee-v7` the first accepted commits of `docstring-parser` give: `py-opt` pass (verdict `1f7917353c2f`), `rust` fail with 1,301 hard divergences in 18,000 cases (verdict `7477d1c88ac1`), `py-twin` fail with 566 (verdict `e4d307b19205`). Attempt rows are written with `rejudged_under`.
- Why: `py-opt` kept the original's regular expressions and string handling, so lone surrogates, case folding, regex titles and stale section patterns behave as in the original. The rust arm replaced them with hand-written matching and the `regex` crate, and the twin copied that design, so both lost those edge behaviors. This is the clearest case so far of a redesign that is faster and subtly different.
- Next: verdict for `docstring-parser-rust` attempt 2 when it returns; then the twin's second attempt, which must mirror the fixed rust arm.

## [2026-11-28] feat | sortedcontainers passes the wider oracle in all arms
- What: the re-judgment of `sortedcontainers` `py-opt` (verdict `4e5af8a569c5`) and `py-twin` (verdict `9f376b8d97f2`) passed with 0 hard and 0 soft on 4,800 fuzz programs. With the rust arm's second attempt, all three arms of `sortedcontainers` pass the wider oracle. The three `docstring-parser` arms are being judged again in the background.
- Why: the two pure-Python arms use Python integers, so slice arguments near the machine limit never overflowed there. Only the rust arm had the bug.
- Next: results of the `docstring-parser` re-judgment, then second attempts as slots free up.

## [2026-11-28] fix | wider oracles locked; first re-judgments and the first second attempt
- What: the referee is at `referee-v7` (wider generators for `hyperframe`, `sortedcontainers` and `docstring-parser`). Both `jmespath` blind arms are accepted and merged (`rust` `cb3f17df0181`, `py-opt` `53c3013bc872`). Under the wider oracle the first accepted commits of `sortedcontainers` `rust` (252 hard divergences) and of `hyperframe` `rust` (1059), `py-opt` (237) and `py-twin` (789) fail. `sortedcontainers-rust` attempt 2 passed after 7 minutes (verdict `49e38aaa5ec7`) and replaced the arm on `main`. `docstring-parser-rust` attempt 2 and `jmespath-py-twin` are running.
- Why: the sweep's findings are now cases in the generators, so the referee itself reports them and gives each second attempt a smallest diverging case. The `sortedcontainers` fix was one line: a slice step near the integer limit wrapped an index addition; a saturating add ends the loop as the original does. The `hyperframe` failures are larger: the rust arm put base classes from the extension into the class hierarchy, cannot be pickled, and reads memoryviews by bytes where the original counts items.
- Next: second attempts for the `hyperframe` arms and the `docstring-parser` twin as slots free up, until 20:45 UTC; then the benchmark block.

## [2026-11-28] fix | M3 red-team sweep found divergences in accepted arms; oracles are being widened
- What: the sweep of `h11`, `docstring-parser`, `sortedcontainers` and `hyperframe` wrote 13 finding scripts under `runs/redteam/`. On declared types: `docstring-parser` `rust` has 6 (3 shared with its twin, 1 more shared in part), `sortedcontainers` `rust` has 1, `hyperframe` has 4 in `rust` and `py-twin` and 1 in `py-opt`. `h11` has none on declared types. Two helpers are adding these case classes to the three oracles; the tag will be `referee-v6`.
- Why: 15 of 15 first-attempt passes looked too good, and they were: the generators did not produce lone surrogates, regex metacharacters in custom section titles, slice steps near the integer limit, pickling of frames or unusual memoryviews. The sweep also confirmed that every rust arm is a real port (no `unsafe`, single-threaded, algorithms in Rust) and gave rough shares of profile time that stay in Python: about 15% for `h11`, 10% for `docstring-parser`, 25 to 30% for `sortedcontainers`, 10% for `hyperframe`.
- Next: commit the widened oracles, tag and lock `referee-v6`, judge the nine arms again, start second attempts for the arms that fail. Hard stop for fixes at 20:45 UTC, then the benchmark block.

## [2026-11-28] feat | analysis script reworked for a design factor below 1
- What: `scripts/analyze.py` now reports, per library, the five factors with the range over runs, a verdict per factor against the library's A/A noise band (faster, slower, not distinguishable), the decomposition in log2 units with an identity check, the pre-registered language share with a flag where it is not meaningful, factors per size and per benchmark, and the statement lines that each rust arm keeps in Python.
- Why: the twins of the main libraries run slower than the originals in development numbers, so the design factor is below 1 and the language share exceeds 1. A share above 100% misleads, and the M3 research gate advised to lead with log2 terms that add up. On the pilot's smoke manifest the script gives total 15.0, design 0.54, language 30.1, and marks the share as not meaningful.
- Next: fill it with real data from the benchmark block.

## [2026-11-28] feat | hyperframe complete; jmespath rust passed and held; M3 research gate
- What: the referee passed `hyperframe-py-twin` (verdict `e0c12231185c`, 14 minutes) and `jmespath-rust` (verdict `cb3f17df0181`, commit `85c55ed`, 31 minutes, 992 tests, 9,000 fuzz cases), both with 0 hard and 0 soft. Four main libraries are complete. `jmespath-rust` stays on branch `worktree-agent-a357e0c9e1af3fa14` until `jmespath-py-opt` (started 18:11 UTC) is final. The M3 research gate wrote `docs/research/2026-11-28-m3-*.md`: novelty holds at the narrowed claim. A red-team sweep of the four complete main libraries is running.
- Why: 15 verdicts, 15 passes on the first attempt. That is itself a finding to treat with care: either the briefs and fast checks make first-attempt passes easy, or the oracles are weaker than the mutants suggest. The twin implementer for `hyperframe` reported two divergences of the accepted rust arm that the referee does not see (`docs/HELD.md`), which supports the second reading for that library. The sweep is the check on this.
- Next: from the research gate, change `scripts/analyze.py`: report log2 factors with the identity check, show the A/A band next to every ratio with the verdicts faster, slower or not distinguishable, and footnote the language share where the design factor is below 1. Then the verdict for `jmespath-py-opt`, the last twin, and the benchmark block.

## [2026-11-28] feat | hyperframe: both blind arms accepted and merged; twin started
- What: the referee passed `hyperframe-py-opt` (verdict `408de22a044f`, 22 minutes, 0 hard and 0 soft). Both blind arms were squashed to `main` together and tagged. `hyperframe-py-twin` started at 17:55 UTC. `jmespath-rust` has run since 17:41 UTC.
- Why: on this library the implementers' numbers for `rust` (1.4 to 1.6 times) and `py-opt` (1.3 to 1.65 times) are about the same. The `py-opt` implementer reported that the referee's source policy blocked two optimizations (`__init_subclass__` and `object.__new__`); the decision entry on the policy already names this cost, and the write-up must repeat it.
- Next: verdict for the twin; `jmespath-py-opt` when the twin's slot is free; then the benchmark block.

## [2026-11-28] feat | hyperframe rust arm passed and held; jmespath rust started
- What: the referee passed `hyperframe-rust` on commit `4d2977d` (verdict `25adaaf8a3c3`, 34 minutes, 109 tests, 12,000 fuzz cases, 0 hard and 0 soft). It stays on branch `worktree-agent-a878cbaaff7d9f980` until `hyperframe-py-opt` is final. `jmespath-rust` started at 17:41 UTC with a hybrid limit of 488 statement lines.
- Why: merge order rule. The implementer measured only 1.4 to 1.6 times and named the cause: per-frame cost is mostly CPython object work (attribute sets, creating the flags object, calling the type), which a port that must return the same Python objects cannot avoid.
- Next: verdict for `hyperframe-py-opt`, merge both, twin; `jmespath-py-opt` when a slot is free.

## [2026-11-28] feat | sortedcontainers complete: three main libraries have all arms
- What: the referee passed `sortedcontainers-py-twin` (verdict `76e8c5540e47`, 9 minutes, 0 hard and 0 soft). `h11`, `docstring-parser` and `sortedcontainers` now have `rust`, `py-opt` and `py-twin` accepted, 12 arms in total with the pilot, every one on the first attempt. `hyperframe-py-opt` started at 17:26 UTC next to `hyperframe-rust` (started 17:03 UTC).
- Why: three complete main libraries is the design's minimum for a result, so from here the benchmark block is what stands between the run and a result. The twin again runs slower than the original (2.8 to 5 times in the implementer's numbers), because the Rust design replaces C `bisect` with hand-written bisection, which is cheap in Rust and expensive in Python.
- Next: `hyperframe` arms and twin, `jmespath` arms and twin, then the quiet benchmark block for all six libraries, the M3 research gate and M4.

## [2026-11-28] feat | sortedcontainers: both blind arms accepted and merged; twin started
- What: the referee passed `sortedcontainers-py-opt` (verdict `47698477ac3a`, 23 minutes, 0 hard and 0 soft). Both blind arms were squashed to `main` together and tagged. `sortedcontainers-py-twin` started at 17:14 UTC. `hyperframe-rust` has run since 17:03 UTC.
- Why: this library was tuned by its author, and the implementer of `py-opt` measured between 0.99 and 1.13 times, which is inside the noise band of the laptop. With the rust arm at 1.05 to 1.9 times, `sortedcontainers` is the case where neither path buys much. The benchmark will say whether any factor clears the A/A band.
- Next: verdict for the twin; `hyperframe-py-opt` when the twin's slot is free; then `jmespath`.

## [2026-11-28] feat | sortedcontainers rust arm passed and held; hyperframe rust started
- What: the referee passed `sortedcontainers-rust` on commit `c8655c7` (verdict `94c7e5095983`, 35 minutes, 297 tests, 4,800 fuzz programs, 0 hard and 0 soft). It stays on branch `worktree-agent-a7d5d565d239330ba` until `sortedcontainers-py-opt` is final. `hyperframe-rust` started at 17:03 UTC with a hybrid limit of 220 statement lines (50% of 440).
- Why: this is the library where the port has to drive live Python lists and compare arbitrary Python objects, and it shows: the implementer measured only 1.05 to 1.9 times, and the arm keeps 666 of 1391 statement lines in Python (limit 695). A small total speedup is a valid result for the study; it says where a rewrite does not pay.
- Next: verdict for `sortedcontainers-py-opt`, merge both, start the twin; `hyperframe-py-opt` when a slot is free; `jmespath` after that (limit 488).

## [2026-11-28] feat | docstring-parser complete: second main library has all arms
- What: the referee passed `docstring-parser-py-twin` (verdict `5bec019ae228`, 9 minutes, 0 hard and 0 soft). `docstring-parser` now has `rust`, `py-opt` and `py-twin` accepted, all on the first attempt. `sortedcontainers-py-opt` started at 16:48 UTC next to `sortedcontainers-rust` (started 16:26 UTC).
- Why: as with `h11`, the twin is the rust arm's Python layer plus a `_core.py` that mirrors `lib.rs`. Its implementer saw it 1.4 to 2.3 times slower than the original, so the design factor is again likely below 1.
- Next: verdicts for the two `sortedcontainers` arms; then its twin; then `hyperframe` and `jmespath`; the quiet benchmark block.

## [2026-11-28] feat | docstring-parser: both blind arms accepted and merged; twin started
- What: the referee passed `docstring-parser-py-opt` (verdict `cbcc9498c683`, 37 minutes, 0 hard and 0 soft). Both blind arms were squashed to `main` together and tagged. `docstring-parser-py-twin` started at 16:36 UTC. The referee has a tag `referee-v5` with one change to the benchmark command only.
- Why: the `py-opt` implementer found that the original's output depends on the Python version, because `inspect.cleandoc` changed in 3.13. The `pypy` arm runs the original on PyPy 3.11, so its outputs can differ from CPython 3.13 for a reason that has nothing to do with a wrong arm. In `referee-v5` the benchmark records such a digest difference of the `pypy` arm as a note. Verdict code is the same as in `referee-v4`, so `oracle.lock` stays on `referee-v4` and benchmark runs use the `referee-v5` clone.
- Next: verdict for the twin; start `sortedcontainers-py-opt` when a slot is free.

## [2026-11-28] feat | docstring-parser rust arm passed; held off main until its sibling is final
- What: the referee passed `docstring-parser-rust` on commit `460593e` (verdict `b131827afa15`, 39 minutes, 254 tests, 18,000 fuzz cases, 0 hard and 0 soft). The attempt row and the verdict file are committed. The arm itself stays on its branch `worktree-agent-a346b8b77fc6b8ac9`. `sortedcontainers-rust` started at 16:26 UTC.
- Why: the merge order rule keeps an accepted blind arm off `main` while its sibling still works, so that a retry of `docstring-parser-py-opt` could never start in a tree with the rust arm. The free slot went to the next library's rust arm, which is the long pole: its port has to drive live Python lists from Rust because the tests and the fuzz read the internal layout.
- Next: verdict for `docstring-parser-py-opt`, then merge both and start `docstring-parser-py-twin`.

## [2026-11-28] feat | h11 complete: py-twin accepted; first main library has all arms
- What: the referee passed `h11-py-twin` (verdict `5423f14e5ae8`, 9 minutes, 0 hard and 0 soft). `h11` now has `rust`, `py-opt` and `py-twin` accepted, all on the first attempt. `docstring-parser-py-opt` started at 15:56 UTC next to `docstring-parser-rust` (started 15:44 UTC).
- Why: the twin copies the rust arm's Python layer and replaces the extension with `_core.py`, function by function. Its implementer saw it run 4 to 7 times slower than the original. If the benchmark confirms that, the Rust design is a worse design for Python on this library, the design factor is below 1, and the language factor is larger than the total speedup. That is a result the four-arm design could not show.
- Next: verdicts for the two `docstring-parser` arms, then its twin; then `sortedcontainers`.

## [2026-11-28] feat | h11: rust and py-opt accepted on the first attempt; all six oracles in referee-v4
- What: the referee passed `h11-rust` (verdict `2ed86fd652d6`, 36 minutes) and `h11-py-opt` (verdict `fe32d5199050`, 37 minutes), both with 78 tests and 12,000 fuzz cases, 0 hard and 0 soft. Both were squashed to `main` together and tagged. `oracle.lock` now points at `referee-v4`, which holds verified oracles for all six libraries (`docs/strength/main-libraries.md`). `cases/<library>/SURFACE.md` and `workloads-sample.py` exist for every main library. `h11-py-twin` and `docstring-parser-rust` started at 15:44 UTC.
- Why: the hybrid rule worked as intended for `h11`: the rust arm keeps 260 of 822 statement lines in Python (limit 411) and moved the buffer, readers, writers, header handling and state machine into Rust. Both blind arms were merged only after both verdicts, which is the new merge order. The implementers' own numbers (rust 2.5 to 4.5 times, py-opt 1.6 to 3.2 times) suggest a much smaller gap between Rust and optimized Python than on the pilot; only the benchmark decides.
- Next: verdicts for `h11-py-twin` and `docstring-parser-rust`; start `docstring-parser-py-opt` when a slot is free; quiet benchmark block.

## [2026-11-28] infra | benchmark pipeline proven on the pilot; samples and oracles for the main libraries
- What: a smoke run of the referee's `bench` command timed all six arms of `mdurl` on the laptop in 7 minutes with 0 problems. Runnable public workload samples now exist for `h11`, `docstring-parser`, `sortedcontainers` and `hyperframe` (`cases/<library>/workloads-sample.py`). The `hyperframe` oracle is verified in the referee repository (50 of 50 mutants, commit `40aa2dc`, after the tag `referee-v3`). A helper writes the `jmespath` oracle.
- Why: the smoke run ran while agents worked, so its numbers are not results; it proves that builds, digests, the wall-clock check and the manifest work with a rust arm. It showed on the pilot: rust 6 to 64 times the original, `py-opt` 1.7 to 15 times, `py-twin` between 0.3 and 1.3 times, PyPy between 0.24 and 3.9 times. If the quiet runs agree, the pilot's speedup is almost all language, and prediction 2 (stay factor under 2) fails on the pilot. The samples give implementers a way to measure without reading the referee.
- Next: verdicts for the `h11` arms; tag `referee-v4` once the `jmespath` oracle is checked; quiet benchmark runs.

## [2026-11-28] decision | M2 retro: what the loop got wrong, and what changed
- What: the pilot `mdurl` has all three built arms accepted on the first attempt (`rust` 35 minutes, `py-opt` 37, `py-twin` 10). The red-team sweep ran about 9.5 million cases per arm and found no divergence on declared types; 11 scripted divergences of the `rust` arm on undeclared types and `str` subclasses are in `docs/HELD.md`. The referee is at `referee-v3`. `h11-py-opt` and `h11-rust` started at 15:04 UTC.
- Why, as a list of what went wrong and the rule that came out of it:
  1. The first referee trusted code that ran inside its own measuring processes; 13 of 27 cheats passed. Now: sandbox, install by copy, source policy, wall-clock check. Rule lines are in `AGENTS.md`.
  2. Temp files filled the disk and fired the kill rule. Now: the referee deletes its results and refuses to start under 6 GB free; rule line added.
  3. A retry of a blind arm would start in a tree that holds its accepted sibling. Now: merge order rule.
  4. The strict "no loops in the Python layer" rule for rust arms cannot hold where upstream tests import internals. Now: a 50% statement-share limit for the main libraries, set before their arms started.
  5. The GitHub Actions account has no credits. Now: laptop fallback, three repeats, ranges, an A/A arm.
  6. A helper ran a private copy of an old runner. Now: helpers are told never to do that, and to check `df` around mutant runs.
- Did the loop change for the pilot's arms? No. The three `mdurl` arms ran and were judged under `referee-v1`; the later tags add libraries, a manifest field and the hybrid rule, and leave the `mdurl` oracle and its rules as they were. The pilot is not rerun.
- What the pilot says about budgets: 60 minute boxes were enough with room to spare on a 552-line library. The main libraries are 3 to 8 times larger, so the box stays at 60 minutes.
- Next: verdicts for the `h11` arms; three quiet laptop benchmark runs for `mdurl` when no implementer runs; oracle for `hyperframe` (helper running) and `jmespath`.

## [2026-11-28] decision | M2 research gate: novelty narrowed, claim and controls adjusted
- What: two reports in `docs/research/2026-11-28-m2-*.md`. A decision entry narrows the claim and adds three controls. `scripts/analyze.py` shows the range over runs when there are fewer than five. The referee's benchmark manifest records power source and thermal state on macOS (referee commit `8fde70a`, after the tag).
- Why: the gate found a post of 2026-11-22 that used a Python port of Rust logic as a control on one workload without a referee. The idea of a same-design control is therefore not new; the multi-library, refereed, fixed-budget setting still is, as far as two checks can tell. The merge-order rule closes a real leak: a retry of one blind arm would otherwise start in a tree that holds its accepted sibling.
- Next: finish the pilot (py-twin verdict, three laptop benchmark runs), read the red-team sweep, write the M2 retro.

## [2026-11-28] feat | pilot: mdurl rust and py-opt arms accepted on the first attempt
- What: the referee passed `mdurl-rust` (verdict `25981d44908e`, 35 minutes) and `mdurl-py-opt` (verdict `f4ada327b903`, 37 minutes). Both were squashed to `main` with trailers and tagged `accepted/mdurl-rust` and `accepted/mdurl-py-opt`. Attempt rows are in `runs/attempts.jsonl`. The `sortedcontainers` oracle was verified and committed to the referee (49 of 50 mutants).
- Why: both arms ran blind to each other under equal 60 minute boxes. The implementers' own numbers suggest a large stay factor for `py-opt` (up to 16 times at the largest size), which runs against prediction 2; only the benchmark runs decide that. The rust arm has 130 soft divergences, which are exception messages that differ while the class matches; the design counts those as soft.
- Next: `mdurl-py-twin` (running), three laptop benchmark runs, the M2 research gate and the retro.

## [2026-11-28] feat | h11 oracle verified
- What: `oracle/h11/` in the referee repository passed the identity run with timing and a mutant run: 46 of 50 caught (fuzz alone 45). The report is `runs/strength/h11-mutants.json`. The referee commit is `6e5434f`, after the `referee-v1` tag.
- Why: the helper that wrote the oracle was stopped by the disk incident before it verified its work, so the orchestrator ran the checks. One survivor suggested that nothing tested whether events are frozen, so the fuzz now tries to set and delete event attributes. The four survivors are equivalent: an overload stub, a search start offset that an earlier check makes harmless, `init=False` on a class that defines its own `__init__`, and an implicit `return None`.
- Next: tag `referee-v2` with the `h11` and `sortedcontainers` oracles before the `h11` arms start, and write `docs/strength/h11.md`.

## [2026-11-28] feat | M1 done: referee-v1 locked, pilot arms started
- What: after the restart the full cheat run rejected 28 of 28 and the mutant run caught 47 of 50 with 3 equivalent survivors. The referee was tagged `referee-v1` (`97231c2`) and locked in `oracle.lock`. `docs/strength/mdurl.md` reports identity, mutants and cheats. The wrappers `scripts/referee.sh` and `scripts/fast-check.sh` run from a clone of the tag. Two implementers started on `mdurl`: `py-opt` and `rust`.
- Why: the design allows no arm before the referee is proven on the original, on mutants and on cheats. Daniel said during the run that the GitHub Actions account has no credits, so timing moves to the design's laptop fallback with three repeats; the decision entry names the limits.
- Next: referee verdict on each implementer's commit, then `mdurl-py-twin`, then three laptop benchmark runs and the first results row.

## [2026-11-28] fix | kill rule fired: disk full from leaked referee temp files; run stopped
- What: free disk fell to 0 GB at about 13:44 UTC. The run stopped under rule 8. Before that, the red team wrote 27 cheats for `mdurl` and 13 passed the first referee. The referee was rewritten (sandbox, install by copy, source policy, wall-clock timing check) and then rejected all 27, plus one added by the orchestrator. The `docstring-parser` oracle was written and passed identity and mutants (47 of 50 by fuzz, survivors equivalent). The `h11` oracle is unfinished.
- Why: the first runner wrote each fuzz result to a `mkstemp` file and never deleted it. After the generators got long inputs, one result was about 90 MB. Mutant runs write two per mutant, and a helper ran mutants for `h11` from a private copy of the old runner at the same time as the orchestrator's own runs. Together they wrote about 15 GB. The fix: results go to a folder that the caller deletes, the referee refuses to start under 6 GB free, long fuzz inputs are shorter, and `AGENTS.md` has a rule line. All temp files of this run were deleted; 17 GB are free again.
- Next: a restarted session checks the kill rules, then finishes M1 from `docs/STATE.md`: one full cheat run and one mutant run on the referee's current commit, the tag, `oracle.lock`, then the pilot arms.

## [2026-11-28] infra | M1 in work: toolchain, selection, referee code, research gate
- What: installed Rust 1.100.1, CPython 3.13.5, PyPy 3.11.13, `maturin`, `pytest` and `pyperf`. Wrote `docs/selection.md` with 200 verdicts. Vendored the pilot `mdurl` and the five main originals. Wrote the referee runner (verdict, cheats, mutants, bench) and the `mdurl` oracle in the referee repository. Added `scripts/referee.sh`, `scripts/fast-check.sh` and `scripts/analyze.py`. Ran the M1 research gate.
- Why: the design wants the candidate table and a proven referee before any arm runs. The selection rule left ten points open, so they were fixed first and recorded as orchestrator calls. Mutants showed two generator gaps (surrogate boundaries, a repeated non-ASCII `exclude`), so the generators were widened before the tag. The research gate found that novelty holds and suggested a single-thread rule for Rust arms and an A/A copy of the original in each benchmark job; both were added because they are cheap and close real holes.
- Next: read the red-team report, fix any cheat that passes, tag `referee-v1`, write `oracle.lock`, then start `mdurl-py-opt` and `mdurl-rust`.

## [2026-11-28] init | repository, rules, design and M0 research
- What: created the repository with `AGENTS.md`, the design with its pre-registration, the M0 research report, the task queue, the briefs in `prompts/`, and the `implementer` and `red-team` subagent definitions.
- Why: Daniel asked for a contrarian Rust project that runs for hours without him, with an orchestrator, implementers and a red team, and with a research check at every milestone. The documents carry the context, because the orchestrator session starts with none.
- Next: M1, starting with the toolchain manifest and `docs/selection.md`.
