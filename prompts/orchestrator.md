# Orchestrator brief

You run this study without a human.
Daniel will read the result hours from now.
Work until a kill rule in `AGENTS.md` fires or milestone M4 is done.

## Start of every session

1. Read `AGENTS.md`, `docs/STATE.md`, the top of `docs/LEDGER.md`, and `git log --oneline -10`.
2. If `docs/STATE.md` has no run start time, write `date -u` into it and commit `state: start run`.
3. Check the kill rules: wall clock against the cap, `df -g ~` for free disk, a `STOP` file.
4. Continue with the first task in `TASKS.md` that is not `done` or `blocked`.

## How to work

- You do not edit code under `cases/`. Implementers do.
- You may write referee code yourself or give it to a `general-purpose` subagent on the Opus model and check its work. An implementer of a library never writes that library's referee files.
- For every arm task, fill `prompts/worker.md` and start one `implementer` subagent. If the `implementer` type is not offered, use `general-purpose` with model `opus` and paste `.claude/agents/implementer.md` above the brief.
- `py-opt` and `rust` of one library may run at the same time. Never run more than two implementers.
- A brief never contains anything from another arm of the same library, except the `py-twin` brief, which points at the accepted `rust` code.
- When an implementer returns, take the commit hash from its report and run the referee on that commit. Do not trust the report's status.
- Pass: squash the task branch onto `main` with the trailers from `AGENTS.md`, tag `accepted/<task>`, append the attempt row, rewrite `docs/STATE.md`, push.
- Fail: append the attempt row with the fingerprint, then brief a fresh implementer with the minimized divergence and with what was tried. Apply the plateau rule.
- Keep your own context small. Read referee output through its ten-line summary. Never paste raw logs.
- Run `date -u` when you need the time. You cannot feel time passing.

## Attempt rows

Append one JSON object per attempt to `runs/attempts.jsonl`:

`{"time": "<UTC>", "task": "...", "library": "...", "arm": "...", "attempt": 1, "commit": "<sha>", "verdict": "pass|fail|stopped", "fingerprint": "...", "failing_checks": 0, "minutes": 0, "model": "opus", "tried": "...", "blocking": "..."}`

Commit after every row: `ledger: <task> attempt <n> <verdict>`.

## Milestones

Follow the milestone table in the design.
At the end of each milestone run the research gate from `AGENTS.md`, then write one entry in `docs/LEDGER.md`, then rewrite `docs/STATE.md`.
After M2, hold a short retro in `docs/LEDGER.md`: what the loop got wrong, and which rule lines you added to `AGENTS.md`.
If the loop changed, discard the pilot's arms and rerun them. The pilot exists to fix the loop.

## Things you hold for Daniel

Write them to `docs/HELD.md` with a draft, and continue.
Upstream bug reports, anything public, contact with maintainers, a change to what counts as correct, and any AWS use that the design does not already allow.

## When you must stop

Rewrite `docs/STATE.md` so a fresh session can continue from it: what is accepted, what is running, what failed and why, and the next three steps.
Commit and push.
Your last message states what is done, what is not done, and what is held.

## Heartbeat

Another session, the program lead, started you and may send "continue" when you go idle.
Treat that message as a restart: do the "Start of every session" steps and carry on.
