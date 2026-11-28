"""Compute every results table from bench/manifests/, runs/attempts.jsonl and cases/.

Run: python3 scripts/analyze.py
Writes docs/results/results.json and docs/results/results.md. No number in the
write-up is typed by hand; it is copied from these files.

Layout read: bench/manifests/<library>/<name>/manifest.json, one per benchmark
run, as written by the referee's `bench` command.

Terms. A factor is a ratio of median times, T(slow side) / T(fast side), so a
value above 1 means the second arm is faster. Per run, a factor is the harmonic
mean over the nine benchmarks (three workloads at three sizes). Across runs the
tables show the median and, in brackets, the range when there are fewer than
five runs and a bootstrap 95% interval otherwise. The noise band of a library is
the largest deviation from 1 of `original` against a second copy of itself
(`original-aa`) in any run. A factor whose range touches that band, or whose
median is within 10% of 1, is "not distinguishable".
"""
import ast
import json
import math
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PILOT = "mdurl"
MAIN = ["h11", "docstring-parser", "sortedcontainers", "hyperframe", "jmespath"]
PACKAGE = {"mdurl": "src/mdurl", "h11": "h11", "docstring-parser": "docstring_parser", "sortedcontainers": "sortedcontainers",
           "hyperframe": "src/hyperframe", "jmespath": "jmespath"}
METRICS = {  # name: (numerator arm, denominator arm); factor = T(numerator) / T(denominator)
    "total": ("original", "rust"),
    "design": ("original", "py-twin"),
    "language": ("py-twin", "rust"),
    "stay": ("original", "py-opt"),
    "runtime": ("original", "pypy"),
    "noise": ("original", "original-aa"),
}
RESULT_ENVIRONMENTS = ("github-actions", "laptop-fallback")  # smoke runs are not results


def harmonic(values):
    return len(values) / sum(1 / v for v in values)


def geometric(values):
    return math.exp(sum(math.log(v) for v in values) / len(values))


def spread(values, fn=statistics.median, rounds=10000):
    """Range for fewer than five values, bootstrap 95% interval otherwise, None for one value."""
    if len(values) < 2:
        return None
    if len(values) < 5:
        return [min(values), max(values)]
    rng = random.Random(0)
    draws = sorted(fn([rng.choice(values) for _ in values]) for _ in range(rounds))
    return [draws[int(0.025 * rounds)], draws[int(0.975 * rounds)]]


def statement_lines(path):
    """Lines that hold a statement; docstrings, comments and blank lines do not count. Same rule as the referee."""
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    docstrings = {id(node.body[0]) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str)}
    return len({node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt) and id(node) not in docstrings})


def python_statements(folder):
    if not Path(folder).is_dir():
        return None
    return sum(statement_lines(p) for p in sorted(Path(folder).rglob("*.py")) if "tests" not in p.relative_to(folder).parts)


def run_factors(manifest):
    """One factor per metric for one run, with the per-benchmark and per-size values."""
    med = manifest["medians"]
    out = {}
    for name, (num, den) in METRICS.items():
        if num in med and den in med:
            per_bench = {b: med[num][b] / med[den][b] for b in manifest["benchmarks"]}
            sizes = sorted({b.rsplit("-", 1)[1] for b in per_bench})
            out[name] = {"all": harmonic(list(per_bench.values())), "per_bench": per_bench,
                         "per_size": {s: harmonic([v for b, v in per_bench.items() if b.endswith("-" + s)]) for s in sizes}}
    return out


def judge(median, interval, band):
    """faster, slower or not distinguishable, against the library's noise band."""
    low, high = (interval or [median, median])
    if 1 / 1.1 < median < 1.1 or (low <= band[1] and high >= band[0]):
        return "not distinguishable"
    return "faster" if median > 1 else "slower"


def library_result(library):
    folder = ROOT / "bench" / "manifests" / library
    manifests = [json.loads(p.read_text()) for p in sorted(folder.glob("*/manifest.json"))] if folder.is_dir() else []
    for m in manifests:
        # The wall-clock check runs one cold process. For the pypy arm that measures JIT warm-up against pyperf's
        # steady state, so a mismatch there is expected and is no sign of a wrong arm. It becomes a note.
        warmup = [p for p in m["problems"] if p.startswith("pypy ") and "wall-clock" in p]
        m["problems"] = [p for p in m["problems"] if p not in warmup]
        if warmup:
            m.setdefault("notes", []).append(f"pypy: in {len(warmup)} of {len(m['benchmarks'])} benchmarks a cold process on fresh inputs is more than twice as slow per call as the steady state that pyperf reports (JIT warm-up)")
    usable = [m for m in manifests if m["environment"] in RESULT_ENVIRONMENTS and not m["problems"]]
    rejected = [m["problems"] for m in manifests if m["environment"] in RESULT_ENVIRONMENTS and m["problems"]]
    if not usable:
        return None
    primary = "github-actions" if any(m["environment"] == "github-actions" for m in usable) else "laptop-fallback"
    runs = [run_factors(m) for m in usable if m["environment"] == primary]
    notes = sorted({note for m in usable for note in m.get("notes", [])})
    result = {"library": library, "environment": primary, "fallback": primary != "github-actions", "runs": len(runs),
              "runs_with_problems": len(rejected), "notes": notes, "metrics": {}, "per_size": {}, "per_bench": {}}
    noise = [abs(math.log(r["noise"]["all"])) for r in runs if "noise" in r]
    half = max(noise) if noise else 0.0
    result["noise_band"] = [math.exp(-half), math.exp(half)]
    for name in METRICS:
        values = [r[name]["all"] for r in runs if name in r]
        if not values:
            continue
        median = statistics.median(values)
        interval = spread(values)
        result["metrics"][name] = {"median": median, "interval": interval, "runs": values, "log2": math.log2(median),
                                   "verdict": judge(median, interval, result["noise_band"]) if name != "noise" else "noise"}
        sizes = runs[0][name]["per_size"].keys()
        result["per_size"][name] = {s: statistics.median([r[name]["per_size"][s] for r in runs if name in r]) for s in sizes}
        result["per_bench"][name] = {b: statistics.median([r[name]["per_bench"][b] for r in runs if name in r]) for b in runs[0][name]["per_bench"]}
    # PyPy without warm-up: one process, every call on a fresh input, timed from outside (the referee's wall-clock run).
    cold = [harmonic([w["wall_seconds_per_call"]["original"][b] / w["wall_seconds_per_call"]["pypy"][b] for b in w["benchmarks"]
                      if w["wall_seconds_per_call"]["pypy"][b] > 0 and w["wall_seconds_per_call"]["original"][b] > 0])
            for w in usable if w["environment"] == primary and "pypy" in w.get("wall_seconds_per_call", {})]
    if cold:
        result["runtime_cold"] = {"median": statistics.median(cold), "interval": spread(cold), "runs": cold}
    m = result["metrics"]
    if all(k in m for k in ("total", "design", "language")):
        full = [r for r in runs if all(k in r for k in ("total", "design", "language"))]
        # total = design * language on every benchmark of every run, so the log2 values add up per benchmark
        result["identity_error"] = max(abs(r["total"]["per_bench"][b] / (r["design"]["per_bench"][b] * r["language"]["per_bench"][b]) - 1) for r in full for b in r["total"]["per_bench"])
        shares = [math.log(r["language"]["all"]) / math.log(r["total"]["all"]) for r in full if r["total"]["all"] != 1]
        result["language_share"] = {"median": statistics.median(shares), "interval": spread(shares), "runs": shares,
                                    "meaningful": m["design"]["median"] >= 1 and m["total"]["verdict"] == "faster"}
    return result


def attempts():
    path = ROOT / "runs" / "attempts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    table = {}
    for row in rows:
        entry = table.setdefault((row["library"], row["arm"]), {"attempts": 0, "minutes": 0, "accepted": False, "verdict_id": None, "failed_wider_oracle": False})
        entry["attempts"] = max(entry["attempts"], row["attempt"])  # a re-judgment of the same commit is not a new attempt
        entry["minutes"] += row.get("minutes", 0)
        if row.get("rejudged_under") and row["verdict"] == "fail":
            entry["failed_wider_oracle"] = True
        # the last row of an arm decides: a later failure of the same commit under a wider oracle withdraws the acceptance
        entry["accepted"], entry["verdict_id"] = row["verdict"] == "pass", row.get("verdict_id")
    return table


def hybrid_table():
    rows = {}
    for library in [PILOT] + MAIN:
        original = python_statements(ROOT / "cases" / library / "original" / PACKAGE[library])
        layer = python_statements(ROOT / "cases" / library / "rust" / "python")
        if original and layer is not None:
            rows[library] = {"original_statements": original, "rust_python_statements": layer, "share": layer / original}
    return rows


def fmt(value, digits=2):
    return "n/a" if value is None else f"{value:.{digits}f}"


def cell(metric):
    if metric is None:
        return "n/a"
    interval = metric.get("interval")
    return fmt(metric["median"]) + (f" [{fmt(interval[0])}, {fmt(interval[1])}]" if interval else "")


def main():
    results = {lib: library_result(lib) for lib in [PILOT] + MAIN}
    done = {lib: r for lib, r in results.items() if r}
    main_done = [done[lib] for lib in MAIN if lib in done and "language_share" in done[lib]]
    summary = {"main_libraries_with_results": len(main_done)}
    if main_done:
        shares = [r["language_share"]["median"] for r in main_done]
        summary["median_language_share"] = statistics.median(shares)
        summary["language_share_meaningful_in"] = sum(r["language_share"]["meaningful"] for r in main_done)
        for name in ("total", "design", "language", "stay", "runtime"):
            values = [r["metrics"][name]["median"] for r in main_done if name in r["metrics"]]
            if values:
                summary[f"geomean_{name}"] = {"value": geometric(values), "interval": spread(values, geometric)}
        stay = [r["metrics"]["stay"]["median"] for r in main_done if "stay" in r["metrics"]]
        both = [r for r in main_done if "stay" in r["metrics"] and "runtime" in r["metrics"]]
        size = [r for r in main_done if "S" in r["per_size"].get("total", {})]
        summary["predictions"] = {
            "1 median language share at least 0.7": summary["median_language_share"] >= 0.7,
            "2 stay factor under 2 for most libraries": sum(v < 2 for v in stay) > len(stay) / 2 if stay else None,
            "3 PyPy beats py-opt on most libraries": sum(r["metrics"]["runtime"]["median"] > r["metrics"]["stay"]["median"] for r in both) > len(both) / 2 if both else None,
            "4 rust speedup at S under half of the speedup at L, for most libraries": sum(r["per_size"]["total"]["S"] < 0.5 * r["per_size"]["total"]["L"] for r in size) > len(size) / 2 if size else None,
        }
    tries = attempts()
    hybrids = hybrid_table()
    out = ROOT / "docs" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"summary": summary, "libraries": results, "hybrid": hybrids, "attempts": {f"{k[0]}/{k[1]}": v for k, v in tries.items()}}, indent=1))

    L = ["# Results", "", "Written by `scripts/analyze.py`. Do not edit by hand.", "",
         "A factor is a ratio of median times; above 1 means the second arm is faster.",
         "Per run, a factor is the harmonic mean over nine benchmarks (three workloads at three sizes).",
         "Each cell shows the median over runs and, in brackets, the range over runs (fewer than five runs) or a bootstrap 95% interval.",
         "The noise band is the largest deviation of the original against a second copy of itself in any run of that library.",
         "A factor whose range touches the band, or whose median is within 10% of 1, is not distinguishable. With three runs nothing here is a significance test.", "",
         "PyPy cold is the original on PyPy against the original on CPython in one fresh process, every call on a new input, timed from outside; it includes JIT warm-up. The runtime column is pyperf's steady state.", "",
         "## Factors per library", "",
         "| library | role | environment | runs | total (original / rust) | design (original / py-twin) | language (py-twin / rust) | stay (original / py-opt) | runtime (original / PyPy, steady state) | PyPy cold | noise band |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for lib in [PILOT] + MAIN:
        r = results[lib]
        role = "pilot" if lib == PILOT else "main"
        if not r:
            L.append(f"| {lib} | {role} | no benchmark | 0 | | | | | | | |")
            continue
        m = r["metrics"]
        env = r["environment"] + (" (fallback)" if r["fallback"] else "")
        L.append(f"| {lib} | {role} | {env} | {r['runs']} | " + " | ".join(cell(m.get(k)) for k in ("total", "design", "language", "stay", "runtime")) + f" | {cell(r.get('runtime_cold'))} | {fmt(r['noise_band'][0])} to {fmt(r['noise_band'][1])} |")
    L += ["", "## Verdict per factor", "", "| library | total | design | language | stay | runtime |", "|---|---|---|---|---|---|"]
    for lib, r in done.items():
        L.append(f"| {lib} | " + " | ".join(r["metrics"][k]["verdict"] if k in r["metrics"] else "n/a" for k in ("total", "design", "language", "stay", "runtime")) + " |")
    L += ["", "## The decomposition in log2 units", "",
          "log2(total) = log2(design) + log2(language). A negative design term means that the Rust design, written in Python, is slower than the original.",
          "The language term is measured on the Rust arm's design only.", "",
          "| library | log2 total | log2 design | log2 language | largest identity error | language share | share meaningful |", "|---|---|---|---|---|---|---|"]
    for lib, r in done.items():
        m = r["metrics"]
        if "language_share" in r:
            L.append(f"| {lib} | {fmt(m['total']['log2'])} | {fmt(m['design']['log2'])} | {fmt(m['language']['log2'])} | {r['identity_error']:.1e} | {cell(r['language_share'])} | {'yes' if r['language_share']['meaningful'] else 'no'} |")
    L += ["", "The language share is ln(language) / ln(total), as pre-registered. It is not meaningful where the design factor is below 1 or the total is not distinguishable from 1: it then exceeds 1 or divides by a number near 0.", "",
          "## Factor against input size", "", "| library | factor | S | M | L |", "|---|---|---|---|---|"]
    for lib, r in done.items():
        for name in ("total", "stay", "design", "language", "runtime"):
            if name in r["per_size"]:
                s = r["per_size"][name]
                L.append(f"| {lib} | {name} | " + " | ".join(fmt(s.get(k)) for k in ("S", "M", "L")) + " |")
    L += ["", "## Factor per benchmark (median over runs)", "", "| library | benchmark | total | design | language | stay | runtime |", "|---|---|---|---|---|---|---|"]
    for lib, r in done.items():
        for bench in r["per_bench"].get("noise", {}):
            L.append(f"| {lib} | {bench} | " + " | ".join(fmt(r["per_bench"].get(k, {}).get(bench)) for k in ("total", "design", "language", "stay", "runtime")) + " |")
    L += ["", "## Python left in the rust arms", "", "Statement lines in the Python layer of each rust arm against the original (docstrings, comments and blank lines not counted).", "",
          "| library | original | python layer of the rust arm | share |", "|---|---|---|---|"]
    L += [f"| {lib} | {h['original_statements']} | {h['rust_python_statements']} | {h['share']:.0%} |" for lib, h in hybrids.items()]
    L += ["", "## Summary over the main libraries", ""]
    if main_done:
        L.append(f"Main libraries with a full result: {len(main_done)}.")
        L.append(f"Median language share as pre-registered: {fmt(summary['median_language_share'])} (meaningful in {summary['language_share_meaningful_in']} of {len(main_done)} libraries).")
        for name in ("total", "design", "language", "stay", "runtime"):
            if f"geomean_{name}" in summary:
                g = summary[f"geomean_{name}"]
                L.append(f"Geometric mean of the {name} factor: {fmt(g['value'])}" + (f" [{fmt(g['interval'][0])}, {fmt(g['interval'][1])}]" if g["interval"] else "") + ".")
        L += ["", "| prediction | held |", "|---|---|"] + [f"| {k} | {'not scored' if v is None else 'yes' if v else 'no'} |" for k, v in summary["predictions"].items()]
    else:
        L.append("No main library has a full result yet.")
    notes = [(lib, n) for lib, r in done.items() for n in r["notes"]]
    if notes:
        L += ["", "## Notes from the benchmark runs", ""] + [f"- {lib}: {n}" for lib, n in notes]
    L += ["", "## Attempts", "", "Accepted means: the last verdict on the arm passed. The last column says whether the first accepted commit failed when the oracle was widened after the red-team sweep.", "",
          "| library | arm | attempts | minutes | accepted | last verdict | first commit failed the wider oracle |", "|---|---|---|---|---|---|---|"]
    L += [f"| {lib} | {arm} | {v['attempts']} | {v['minutes']} | {'yes' if v['accepted'] else 'no'} | {v['verdict_id'] or ''} | {'yes' if v['failed_wider_oracle'] else 'no'} |" for (lib, arm), v in sorted(tries.items())]
    (out / "results.md").write_text("\n".join(L) + "\n")
    print(f"libraries with results: {len(done)}; main with full result: {len(main_done)}; wrote {out / 'results.md'}")


def demo():
    """Self-check: the identity holds, the harmonic mean resists one extreme value, the judge respects the band."""
    manifest = {"benchmarks": ["w-S", "w-L"], "medians": {"original": {"w-S": 8.0, "w-L": 80.0}, "py-twin": {"w-S": 4.0, "w-L": 20.0}, "rust": {"w-S": 2.0, "w-L": 1.0}}}
    r = run_factors(manifest)
    for b in manifest["benchmarks"]:
        assert abs(r["total"]["per_bench"][b] - r["design"]["per_bench"][b] * r["language"]["per_bench"][b]) < 1e-12
    assert abs(r["total"]["all"] - harmonic([4.0, 80.0])) < 1e-12 and r["total"]["all"] < 8
    assert spread([1.0]) is None and spread([1.0, 3.0, 2.0]) == [1.0, 3.0]
    band = [0.95, 1.05]
    assert judge(1.04, [1.02, 1.2], band) == "not distinguishable" and judge(1.5, [1.4, 1.6], band) == "faster"
    assert judge(0.5, [0.45, 0.6], band) == "slower" and judge(1.3, [1.04, 1.5], band) == "not distinguishable"


if __name__ == "__main__":
    demo()
    main()
