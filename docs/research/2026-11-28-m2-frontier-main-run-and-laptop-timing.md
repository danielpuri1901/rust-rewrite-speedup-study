# M2 research: main-run campaign design and laptop timing

Date: 2026-11-28. Skill: `researching-production-systems`. Sources checked with Exa on this date.

## 1. Decision

Keep the campaign design, and make four changes before M3 timing.
Strip git history and leak paths from each implementer worktree, report attempts as `pass@k` only with the referee as the selector, run the A/A copy interleaved with the arms in every repeat, and check core placement before each run.
Report the three repeats as a range with a t interval, and call a ratio real only when its interval clears the A/A floor.

## 2. Evidence

- Emerging. A guide on trustworthy coding-agent evals says solutions can leak through git reflogs, tags, registries or search. One benchmark fetches dependencies at setup, restricts the agent to its inference endpoint, strips later git history and regrades in fresh containers. Blocking GitHub access changed which tasks a run solved (237 of 351 still passed). Verified fact. Effect: the study blocks web access by rule, but a worktree of the shared repository still holds the other arms' branches and the referee's `bench` output. Give each implementer a copy cut from `original` only. https://patrickroch.dev/posts/agent-evals-you-can-trust/
- Emerging. The same guide says `pass@k` is an oracle upper bound when hidden tests pick the winner, and that repeat runs of one agent vary by several points even at temperature 0. Verified fact. Effect: the study's retry loop uses the referee as selector, so it must be named "best of up to 3 with an oracle selector" in the write-up, and each attempt row must stay in `runs/attempts.jsonl`. https://patrickroch.dev/posts/agent-evals-you-can-trust/
- Emerging. A DeepMind benchmark harness retries a task only when the agent phase never started because of an infrastructure failure, and re-grades only when the grading failed for an infrastructure reason. Verified fact. Effect: separate infrastructure retries (sandbox, disk, build) from real attempts in the attempt row, so the plateau rule counts only real attempts. https://github.com/google-deepmind/gbench/blob/main/docs/evals/swe_bench_pro.md
- Research-only. A post on M4 benchmarking found two-day-stable, low-spread results that were wrong because thread placement was fixed once per process pool and later runs inherited it. Its search excerpt also says a process-level QoS class can confine work to efficiency cores even when a thread asks for user-interactive. Verified fact (excerpt and intro read). Effect: low spread inside one run does not prove a fair run. Record the process QoS and compare A/A across runs, not only within one. https://hiraditya.github.io/posts/performance-analysis-apple-m4/
- Production-proven. Apple's guidance says QoS class is the only lever on Apple silicon and the system decides core type. A university report on M-series benchmarking says macOS has no CPU affinity interface and that a high QoS only makes P-core placement more likely. Verified fact. Effect: pyperf's `--affinity` pinning (a Linux feature in its docs) cannot work here. Use a foreground, high-QoS launch and verify placement by the A/A spread. https://developer.apple.com/documentation/apple-silicon/tuning-your-code-s-performance-for-apple-silicon.md and https://acl.inf.ethz.ch/teaching/fastcode/2025/benchmarking_m_series_apple_cpus.pdf
- Research-only. A teardown of a fanless MacBook Air under ten-minute load found the P cores downclocked once the SoC reached about 75 degrees C, while E cores held speed. Verified fact (one older Air model). Effect: runs longer than a few minutes on a fanless laptop can drift. Cap each repeat at a short block and rest between repeats. https://github.com/ThomasKaiser/Knowledge/blob/master/articles/Exploring_Apple_Silicon_on_MacBookAir10.md

## 3. Design

- Cut each implementer worktree from the pinned `original` tree only, with no other branches, no `bench/` output and no `.git` history beyond one commit.
- Interleave `original`, `original-aa` and the candidate arms inside each repeat, in rotated order per repeat, and rest between repeats. This extends the M1 rule to the laptop.
- Report each ratio as a median over three repeats with a t interval (inference: two degrees of freedom make the multiplier large, about 4.3), and flag any ratio under 1.1 or any A/A spread above 3 percent as not measurable.
- Log process QoS, power source, battery state and pre-run temperature in each manifest.
- Rejected alternative: pin to P cores by tooling. macOS offers no affinity interface, so placement can only be checked, not forced.

## 4. Validation

1. Create a worktree with the new recipe and run `git log --all` and `git branch -a` inside it. Pass: one commit, no other refs. Fail: rebuild the worktree recipe.
2. Run `bench` on `mdurl` `original` against `original-aa` five times with the laptop idle. Pass: every ratio is within 3 percent of 1 and the interval contains 1. Fail: raise repeats or mark the library not measurable.
3. Repeat step 2 with a loop of busy work running beside it. Pass: the ratio spread grows and the manifest records the load. Fail: the load check is blind, so add a stop-on-load guard.
4. Run one repeat for 20 minutes while logging the temperature. Pass: A/A ratios in minutes 15 to 20 match minutes 1 to 5. Fail: shorten each block.

## 5. Unknowns

- Whether this laptop is fanless, and its core split. Open question; check before step 4.
- Whether a t interval from three repeats is useful at all when A/A spread is near 3 percent. Open question; step 2 answers it.
- Whether process QoS changes the Rust versus Python ratio, not only absolute times. Open question; not found in any source.

Confidence: medium-low. The leakage and retry points come from eval guides, not controlled studies, and the Apple silicon facts come from older or single-machine sources.
