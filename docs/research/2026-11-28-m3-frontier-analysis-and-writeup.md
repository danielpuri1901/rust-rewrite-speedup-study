# M3 research: frontier practice for the analysis and the write-up

Date: 2026-11-28. Skill: researching-production-systems. Sources checked with Exa and the arXiv MCP on this date.

## 1. Decision

Report the language and design factors as log ratios side by side, and drop the "language share" from the headline.
A share above 100 percent only says that the design factor is below 1, so show the factors and their sizes instead.
Mark every ratio inside the A/A band as "not distinguishable", and list every prediction and every deviation in two tables.

## 2. Evidence

- Emerging. Forum answers on Oaxaca-Blinder decompositions state that a component can exceed 100 percent of the gap when components have opposite signs, and that the relative share becomes unbounded when the total nears zero. They advise reporting the actual component sizes. Verified fact. Effect: with a design factor below 1 the language share is above 100 percent by arithmetic, not by finding, so the share cannot be the headline. https://www.statalist.org/forums/forum/general-stata-discussion/general/1569090-oaxaca-blinder-decomposition-percentage-greater-than-100
- Emerging. A decomposition guide says the choice of reference path is not set by the data and moves the shares by more than a factor of three, and that Shapley averaging needs every ordering of the factors. Verified fact. Effect: this study has one path (language measured on the twin's design, design measured from the original to the twin), and no arm with the original design in Rust. State that path, and do not call the split unique. https://mikenguyen13.github.io/data_analysis/sec-decomposition.html
- Research-only. Kalibera and Jones propose a confidence interval for the ratio of means and a decision rule against a stated threshold: "may have the same performance" when the interval includes 1. Verified fact. Effect: report each ratio with its interval or range and a stated threshold, not a bare point. https://arxiv.org/pdf/2007.10899
- Emerging. A benchmark runner calls a difference "distinguishable" only when its interval excludes zero and the effect exceeds the A/A interval, and returns "insufficient replicates" below nine. In its own run, a p-value of 0.001 still got "not distinguishable" because the delta stayed inside the A/A interval. A second post found an interleaved design has an A/A floor near 0.3 percent, while a block design had several percent. Verified fact. Effect: three repeats are below that runner's minimum, so the write-up should say the band and the range, never "significant". https://overdrive.sh/docs/concepts/benchmark-methodology and https://www.mehdi.cz/blog/compare-two-versions-by-interleaving-the-runs
- Emerging. A preregistration deviation guide gives one table row per deviation with type, reason, timing, original text and reader impact, and asks authors to report the preregistered analysis next to the changed one. It warns that deviations made after results are known raise bias risk. Verified fact. Effect: the study's hybrid limit, parity scope and referee tags are deviations or unregistered steps, and each needs a row with its timing. https://journals.sagepub.com/doi/full/10.1177/25152459231213802 and https://online.ucpress.edu/collabra/article/10/1/117094/200749/When-and-How-to-Deviate-From-a-Preregistration
- Emerging. An agentic benchmark guide tells authors to isolate agents from ground truth, verify the oracle, inspect outliers, and fuzz with inputs that change the output. A software-engineering guideline says to name the construct a benchmark measures and the capabilities it mixes in. Verified fact. Effect: a referee written during the run is the main validity threat, so publish its version history and the red-team results. https://arxiv.org/abs/2507.02825 and https://llm-guidelines.org/guidelines/benchmarks-metrics/

## 3. Design

- Tables show, per library, log2 of total, language and design factors with total equal to the sum. Add a share column only as a footnote, marked "not meaningful" when the design factor is below 1. State that language is measured on the twin's design only.
- Each ratio is a median over repeats with the min to max range, next to the A/A band from the same runs. Verdict values are "faster", "slower" and "not distinguishable". A ratio under 1.1, or one whose range touches the band, is "not distinguishable". Do not call any three-repeat result significant.
- Put a prediction table first (each pre-registered prediction, its outcome, and the evidence), then a deviation table with timing "before any arm ran" or "after data". List the hybrid limit, the parity scope, the referee tags and the M2 controls as rows.
- Threats section: one model family, a referee changed during the run, a static policy that limits `py-opt`, hybrid ports forced by upstream tests, one laptop, first-attempt passes only. Give the direction each threat likely pushes the ratios.
- Rejected alternative: a single "language share" headline. It breaks when a factor is below 1 and hides the sizes.

## 4. Validation

1. Run `scripts/analyze.py` on the five libraries and the pilot. Pass: total equals language plus design in log2 for every row within 1e-9, and no share is printed unflagged when design is below 1. Fail: fix the script.
2. Feed the script `original` against `original-aa` from every manifest. Pass: every verdict is "not distinguishable". Fail: the band is too narrow, so widen it and record the decision.
3. Inject ratios of 1.05 and 1.5 into a real manifest's noise. Pass: 1.5 is flagged and 1.05 is not. Fail: recheck the threshold logic.
4. Match each entry in `docs/DECISIONS.md` made after the freeze to a deviation row. Pass: none is missing. Fail: add the row before the draft goes to Daniel.
5. Clone the repository fresh and run one command to rebuild the tables for `mdurl`. Pass: the output equals the committed tables. Fail: add the missing pin, hash or version.

## 5. Unknowns

- Whether a three-repeat range can separate any ratio near 1.1 on this laptop. Open question; step 2 answers it.
- Whether the twin's slowdown is a design effect or a twin-quality effect. Open question; no source tests it.
- Whether the referee's strength is shown well enough by the red-team record alone. Open question.

Confidence: medium. The statistics sources are strong and agree, but the decomposition and benchmark runner sources are guides and one product page, and none targets Python-to-Rust ports.
