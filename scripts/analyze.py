"""Compute every results table from bench/manifests/ and runs/attempts.jsonl.

Run: python3 scripts/analyze.py
Writes docs/results/results.json and docs/results/results.md. No number in the
write-up is typed by hand; it is copied from these files.

Layout read: bench/manifests/<library>/<environment>-<job>/manifest.json, one per
benchmark job, as written by the referee's `bench` command.
"""
import json
import math
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PILOT = "mdurl"
MAIN = ["h11", "docstring-parser", "sortedcontainers", "hyperframe", "jmespath"]
METRICS = {  # name: (numerator arm, denominator arm), speedup = T(numerator) / T(denominator)
    "total": ("original", "rust"),
    "design": ("original", "py-twin"),
    "language": ("py-twin", "rust"),
    "stay": ("original", "py-opt"),
    "runtime": ("original", "pypy"),
    "noise": ("original", "original-aa"),
}


def harmonic(values):
    return len(values) / sum(1 / v for v in values)


def bootstrap(values, fn=statistics.median, rounds=10000):
    """95% percentile interval of fn over resamples. With one value there is no interval.

    With fewer than five values a bootstrap says little, so the interval is the plain range.
    """
    if len(values) < 2:
        return None
    if len(values) < 5:
        return [min(values), max(values)]
    rng = random.Random(0)
    draws = sorted(fn([rng.choice(values) for _ in values]) for _ in range(rounds))
    return [draws[int(0.025 * rounds)], draws[int(0.975 * rounds)]]


def job_ratios(manifest):
    """One ratio per metric for one job: harmonic mean over the benchmarks of that job."""
    med = manifest["medians"]
    out = {}
    for name, (num, den) in METRICS.items():
        if num in med and den in med:
            per_bench = {b: med[num][b] / med[den][b] for b in manifest["benchmarks"]}
            out[name] = {"all": harmonic(list(per_bench.values())), "per_bench": per_bench}
            sizes = sorted({b.rsplit("-", 1)[1] for b in per_bench})
            out[name]["per_size"] = {s: harmonic([v for b, v in per_bench.items() if b.endswith("-" + s)]) for s in sizes}
    return out


def library_result(library):
    folder = ROOT / "bench" / "manifests" / library
    manifests = [json.loads(p.read_text()) for p in sorted(folder.glob("*/manifest.json"))] if folder.is_dir() else []
    manifests = [m for m in manifests if not m["problems"]]
    if not manifests:
        return None
    environments = sorted({m["environment"] for m in manifests})
    primary = "github-actions" if "github-actions" in environments else environments[0]
    jobs = [job_ratios(m) for m in manifests if m["environment"] == primary]
    result = {"library": library, "environment": primary, "fallback": primary != "github-actions", "jobs": len(jobs), "metrics": {}, "per_size": {}}
    for name in METRICS:
        values = [j[name]["all"] for j in jobs if name in j]
        if values:
            result["metrics"][name] = {"median": statistics.median(values), "interval": bootstrap(values), "jobs": values}
            sizes = jobs[0][name]["per_size"].keys()
            result["per_size"][name] = {s: statistics.median([j[name]["per_size"][s] for j in jobs if name in j]) for s in sizes}
    if "total" in result["metrics"] and "language" in result["metrics"]:
        shares = [math.log(j["language"]["all"]) / math.log(j["total"]["all"]) for j in jobs if "language" in j and j["total"]["all"] != 1]
        result["language_share"] = {"median": statistics.median(shares), "interval": bootstrap(shares), "jobs": shares}
        # total must equal design times language on every benchmark of every job
        worst = max(abs(j["total"]["per_bench"][b] / (j["design"]["per_bench"][b] * j["language"]["per_bench"][b]) - 1) for j in jobs if "design" in j for b in j["total"]["per_bench"])
        result["identity_error"] = worst
    return result


def attempts():
    path = ROOT / "runs" / "attempts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
    table = {}
    for row in rows:
        entry = table.setdefault((row["library"], row["arm"]), {"attempts": 0, "minutes": 0, "accepted": False})
        entry["attempts"] += 1
        entry["minutes"] += row.get("minutes", 0)
        entry["accepted"] = entry["accepted"] or row["verdict"] == "pass"
    return table


def geometric(values):
    return math.exp(sum(math.log(v) for v in values) / len(values))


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
        for name in ("total", "design", "language", "stay", "runtime"):
            values = [r["metrics"][name]["median"] for r in main_done if name in r["metrics"]]
            if values:
                summary[f"geomean_{name}"] = {"value": geometric(values), "interval": bootstrap(values, geometric)}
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
    out = ROOT / "docs" / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"summary": summary, "libraries": results, "attempts": {f"{k[0]}/{k[1]}": v for k, v in tries.items()}}, indent=1))

    lines = ["# Results", "", "Written by `scripts/analyze.py`. Do not edit by hand.", "",
             "Each cell is the median over benchmark runs of a per-run ratio. In brackets: the range over runs when there are fewer than five, and a bootstrap 95% interval otherwise.",
             "A per-job ratio is the harmonic mean over the nine benchmarks (three workloads at three sizes) of the per-benchmark speedup.",
             "The noise column is the original against a second copy of itself in the same job; a factor inside that band is not a result.", "",
             "| library | role | environment | jobs | total | design | language | stay | runtime (PyPy) | noise | language share |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for lib in [PILOT] + MAIN:
        r = results[lib]
        role = "pilot" if lib == PILOT else "main"
        if not r:
            lines.append(f"| {lib} | {role} | no benchmark | 0 | | | | | | | |")
            continue
        m = r["metrics"]
        env = r["environment"] + (" (fallback)" if r["fallback"] else "")
        lines.append(f"| {lib} | {role} | {env} | {r['jobs']} | " + " | ".join(cell(m.get(k)) for k in ("total", "design", "language", "stay", "runtime", "noise")) + f" | {cell(r.get('language_share'))} |")
    lines += ["", "## Speedup against input size", "", "| library | arm | S | M | L |", "|---|---|---|---|---|"]
    for lib, r in done.items():
        for name, label in (("total", "rust"), ("stay", "py-opt"), ("design", "py-twin"), ("runtime", "pypy")):
            if name in r["per_size"]:
                s = r["per_size"][name]
                lines.append(f"| {lib} | {label} | " + " | ".join(fmt(s.get(k)) for k in ("S", "M", "L")) + " |")
    lines += ["", "## Summary over the main libraries", ""]
    if main_done:
        lines.append(f"Main libraries with a full result: {len(main_done)}.")
        lines.append(f"Median language share: {fmt(summary['median_language_share'])}.")
        for name in ("total", "design", "language", "stay", "runtime"):
            if f"geomean_{name}" in summary:
                g = summary[f"geomean_{name}"]
                lines.append(f"Geometric mean of the {name} factor: {fmt(g['value'])}" + (f" [{fmt(g['interval'][0])}, {fmt(g['interval'][1])}]" if g["interval"] else "") + ".")
        lines += ["", "| prediction | held |", "|---|---|"] + [f"| {k} | {'not scored' if v is None else 'yes' if v else 'no'} |" for k, v in summary["predictions"].items()]
    else:
        lines.append("No main library has a full result yet.")
    lines += ["", "## Attempts", "", "| library | arm | attempts | minutes | accepted |", "|---|---|---|---|---|"]
    lines += [f"| {lib} | {arm} | {v['attempts']} | {v['minutes']} | {'yes' if v['accepted'] else 'no'} |" for (lib, arm), v in sorted(tries.items())]
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print(f"libraries with results: {len(done)}; main with full result: {len(main_done)}; wrote {out / 'results.md'}")


def demo():
    """Self-check: total equals design times language, and the harmonic mean resists one extreme value."""
    manifest = {"benchmarks": ["w-S", "w-L"], "medians": {"original": {"w-S": 8.0, "w-L": 80.0}, "py-twin": {"w-S": 4.0, "w-L": 20.0}, "rust": {"w-S": 2.0, "w-L": 1.0}}}
    r = job_ratios(manifest)
    for b in manifest["benchmarks"]:
        assert abs(r["total"]["per_bench"][b] - r["design"]["per_bench"][b] * r["language"]["per_bench"][b]) < 1e-12
    assert abs(r["total"]["all"] - harmonic([4.0, 80.0])) < 1e-12 and r["total"]["all"] < 8
    assert bootstrap([1.0]) is None and bootstrap([1.0, 3.0, 2.0]) == [1.0, 3.0]


if __name__ == "__main__":
    demo()
    main()
