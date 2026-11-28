# State

Read this first in every session. Rewrite it, do not append. Keep it under 60 lines.

## Goal
Measure how much of an agent-made Rust port's speedup is the language, across several pure-Python libraries, with five arms per library and a code referee.
Done for the first run means: at least three main libraries accepted in all arms, benchmark jobs recorded, results tables computed by script, and a draft write-up held for Daniel.

## Run clock
Run start: not started. The orchestrator writes the start time here (`date -u`) as its first action.
Wall clock cap: 12 hours after the start time.
Daniel is not in the loop. Do not wait for him.

## In progress
Nothing yet. Milestone M0 (research and design) is done.

## Next
1. M1: toolchain with manifest lines, `docs/selection.md`, referee v1 for the pilot library, mutants and cheat suite, research gate.
2. M2: pilot library through all five arms and one benchmark job, research gate, loop retro.
3. M3: main libraries in the pre-registered order.

## Open questions
None that block. Calls made without Daniel are listed in the design under "Orchestrator calls to review".

## Known broken
- The referee repository at `../rust-rewrite-referee` is an empty skeleton.
- The "Commands" section of `AGENTS.md` is empty until the referee exists.
- No toolchain is installed yet: no Rust, no PyPy, no `pyperf`, no `maturin`.
