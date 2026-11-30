# Held for Daniel

Actions that need Daniel's word. Each entry has a draft or a pointer. Newest first.
Nothing here is sent, filed, posted or made public by an agent.

Entry format: `## [YYYY-MM-DD] title` then What, Draft, Why held.

## [2026-11-30] Done at Daniel's word: the CI benchmark rerun, and the post updated with it
- What: on 2026-11-29 Daniel said "Yes, run CI". All six libraries have five GitHub Actions jobs each; `docs/results/results.md` reports them as the primary result. The post on danielpuri.com carries the CI numbers and no longer says "Preliminary" (site repository commit `e3ef147`).
- Still held: the upstream bug report for `mdurl`, and the items below.

## [2026-11-29] Made public at Daniel's request: both repositories
- What: on 2026-11-29 Daniel asked in chat for the repository to be public and linked from his website. Both `danielpuri1901/rust-rewrite-speedup-study` and `danielpuri1901/rust-rewrite-referee` are public, and the post links both (site repository commit `809df75`). A scan of the full git history of both found no secrets, tokens, keys or home-folder paths; the only email is Daniel's, which his site already shows. Every upstream library under `cases/*/original/` keeps its license file.
- Still held: a CI rerun before any wider sharing, the upstream bug report for `mdurl`, and the items below. The CI rerun no longer needs credits, because standard GitHub runners are free for public repositories.

## [2026-11-29] Published at Daniel's request: the write-up on danielpuri.com
- What: on 2026-11-29 Daniel asked in chat to put the write-up on danielpuri.com. A web version in his site's voice is live at https://danielpuri.com/posts/rust-rewrite-speedup.html (site repository commit `bac8d8c`), labelled preliminary: one laptop, three runs per library. It links no repository; both study repositories stay private.
- Still held: making the repositories public, a CI rerun before any wider sharing, and the items below.

## [2026-11-28] The write-up, and everything that would leave the two private repositories
- What: the draft `docs/writeup/2026-11-28-where-the-speedup-comes-from.md` with the results of the first run. On 2026-11-28 nothing was published, posted, filed or sent. Both repositories are private.
- Draft: the file itself. Before any publication: rerun the benchmarks in CI with five jobs per library (the workflow is `.github/workflows/bench.yml` in the referee repository, never run for lack of credits), decide the scope questions below, and read the "Deviations from the plan" and "Limits" sections.
- Why held: rule 12. Publication, a public repository and any post need Daniel's word.

## [2026-11-28] Orchestrator calls made without Daniel, for review
- What: 11 entries in `docs/DECISIONS.md` whose title starts with "Orchestrator call", all dated 2026-11-28, plus the entry on laptop timing. The ones that shape the result most: the reading of the selection rule (`cachetools` and `python-multipart` rejected); 60 and 30 minute time boxes; the source policy that limits what an arm may import; the 50% statement-share rule for hybrid rust arms; parity limited to declared, exact argument types; widening three oracles after acceptance and giving six arms a second attempt; laptop timing with three runs.
- Draft: none needed; each entry has Decision, Why and Rejected.
- Why held: Daniel was not in the loop. Any of these can be reversed, and some reversals mean new arms or new benchmark runs.

## [2026-11-28] `jmespath`: the rust arm's recursion limit depends on how deep the caller is
- What: the original raises `RecursionError` when an expression nests deeper than the interpreter's frame limit allows. The accepted `rust` arm, and the twin that mirrors it, model that limit with a frame counter that assumes a fixed caller depth. The twin's implementer reports cases near the limit where the original succeeds and the arms raise: `'a' + '|b' * 497` called from one function level, and 496 nested parentheses called from module level. The referee's generators call at one fixed depth, so its verdicts pass.
- Draft: add to `oracle/jmespath/fuzz.py` cases that call `search` and `compile` through 0 to 20 extra Python frames with nesting within 30 levels of the limit; rerun the three verdicts. The orchestrator did not reproduce the two cases itself.
- Why held: found after the fix window was planned; the `jmespath` oracle was not widened in this run. The write-up lists it as a known gap.

## [2026-11-28] Red-team sweep of four main libraries: one finding on an undeclared type
- What: the sweep found divergences on declared types in `docstring-parser`, `sortedcontainers` and `hyperframe`; those are handled inside the run (decision of 2026-11-28 on widening three oracles). One more finding stays here: `h11` `py-opt` leaves the connection in state `ERROR` after `send(Data(data="abc"))` with a `str`, where the original stays in `SEND_BODY`. `Data.data` is declared as bytes-like, so this is outside the parity scope.
- Draft: `runs/redteam/h11/README.md` and its script.
- Why held: same scope question as for `mdurl` below.

## [2026-11-28] Two divergences in the accepted `hyperframe` arms that the referee does not see
- What: the implementer of `hyperframe-py-twin` reported that the accepted `rust` arm, and the twin that mirrors it, differ from the original in two ways that the referee's generators do not reach. First, a frame header passed as a `memoryview` with the signed-byte format `b` raises `TypeError`, where the original parses it. Second, the frame and flag classes have an extra base class (`FrameBase`, `FlagsBase`) in their class hierarchy.
- Draft: add to `oracle/hyperframe/fuzz.py` a case that passes headers as `memoryview(...).cast("b")` and a case that records `type(frame).__mro__` names; rerun the verdicts of the three `hyperframe` arms. If the `rust` arm then fails, it needs another attempt and so does its twin.
- Why held: the oracle of a library does not change after its arms started, and the definition of correct does not change during an unattended run (rule 2). The write-up lists this as a known gap of the `hyperframe` oracle. The orchestrator did not reproduce the two cases itself; they come from the implementer's report.

## [2026-11-28] Scope of parity: `str` subclasses and undeclared argument types
- What: the red-team sweep of the accepted `mdurl` arms ran about 9.5 million cases per arm. With the declared argument types (exact `str`, `bool`, `URL`) neither arm differs from the original. The `rust` arm differs in 11 scripted cases that pass a `str` subclass with overridden methods (`strip`, `__len__`, `__getitem__`, `encode`), or `None`, a tuple or bytes where `str` is declared, or an object whose `bool()` changes between calls. `py-opt` matches the original on all of them, because it sends every non-exact type through the original's code.
- Draft: `runs/redteam/mdurl/README.md` lists each case with input, expected and got; one script per finding sits next to it.
- Why held: counting these as failures would change what counts as correct. The referee's generators pass only declared, exact types, and that was fixed before any arm ran. Daniel decides whether subclasses belong in scope. If they do, the `mdurl` `rust` arm fails and needs another attempt, and the generators of every library need subclass cases.

## [2026-11-28] Upstream report draft: `mdurl` 0.1.2 keeps a half-built cache after an error
- What: three behaviors that both blind implementers flagged independently and matched as they are. (1) `encode` and `decode` store the per-`exclude` table in the module cache before filling it. A non-ASCII character in `exclude` raises `IndexError` on the first call, and every later call with the same `exclude` silently uses the partial table. (2) `HOSTLESS_PROTOCOL` and `SLASHED_PROTOCOL` are `defaultdict`s read with `[]`, so every new protocol string adds a key that is never removed. (3) `encode` raises `UnicodeEncodeError` for a `str` that holds a surrogate pair as two code points, where the JavaScript original encodes the pair.
- Draft: issue title "encode/decode cache is stored before it is filled: an invalid `exclude` raises once, then silently works with a partial table". Body: the three points above with a four-line reproduction for (1): `mdurl.encode("a", "\u00e9")` raises `IndexError`; the same call again returns `"a"`. Suggested fix: fill the table first, then store it; use `.get()` for the protocol tables.
- Why held: contact with maintainers and upstream issues need Daniel's word.

