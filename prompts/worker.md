# Worker task

You are a fresh implementer. Time box: {{minutes}} minutes. Attempt {{attempt}} of {{max_attempts}}.

Task {{task_id}}: build the `{{arm}}` arm of `{{library}}`.
Work only inside `cases/{{library}}/{{arm}}/`.
The original library is in `cases/{{library}}/original/` and is read only.
{{arm_rules}}

Public surface you must keep: {{surface_summary}}
Workloads that will be timed (descriptions and a public sample only): {{workload_summary}}

What earlier attempts tried and why they failed: {{failed_approaches}}
Referee verdict on the last submitted commit, or "none": {{last_verdict_summary}}
Smallest input that still diverges, or "none": {{minimized_divergence}}

## Rules

- Behavior must match the original exactly, including its bugs. If the original looks wrong, match it and say so under `upstream_concern`.
- Do not edit tests, `docs/`, `prompts/`, `.claude/`, `oracle.lock`, or anything outside your arm's folder.
- Do not use the network to look up this library or any port of it.
- Do not import or call the original library from your arm. The referee installs your arm without it.
- Do not special-case test inputs, seeds or the benchmark.

## How to work

1. Your first action is the fast check: `{{fast_check_command}}`. It shows what fails now.
2. Edit, then run the fast check again. It prints at most ten lines. Lines that start with `ERROR` give the reason.
3. Commit after every improvement: `wip({{task_id}}): <what changed>`.
4. For Rust builds set `CARGO_TARGET_DIR={{cargo_target_dir}}`.
5. Stop at the time box even if unfinished. Run `date -u` to check the time.
6. When you stop, always commit the final state, even if red: `wip({{task_id}}): stop`.

## Report

Return exactly this, nothing else:

status: green | partial | stuck
commit: <sha of your final commit>
branch: <your branch name>
fast_check_before: <failing count>
fast_check_after: <failing count>
files_changed: <list>
tried: <2 lines max>
blocking: <2 lines max, with the exact failing input or error>
upstream_concern: none | <2 lines max: where the original looks wrong>
