#!/bin/sh
# Laptop fallback benchmark for one library: stage the arms from a git ref, then run the referee's bench command N times.
# Usage: scripts/bench-library.sh <library> [runs=3] [ref=main]
# Run it only when no implementer, compiler or referee run is active. Results go to bench/manifests/<library>/laptop-<n>/.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
lib=$1
runs=${2:-3}
ref=${3:-main}
tag=$(sed -n 's/^tag: //p' "$root/oracle.lock")
remote=$(sed -n 's/^remote: //p' "$root/oracle.lock")
clone="$HOME/.cache/rust-rewrite-study/referee/$tag"
[ -d "$clone/.git" ] || git -c advice.detachedHead=false clone -q --branch "$tag" "$remote" "$clone"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
for arm in original py-opt rust py-twin; do
  git -C "$root" archive "$ref" "cases/$lib/$arm" | tar -x -C "$stage" --strip-components=2
done
python3 - "$root" "$lib" "$ref" "$stage" <<'PY'
import json, subprocess, sys
root, lib, ref, stage = sys.argv[1:]
g = lambda *a: subprocess.run(["git", "-C", root, *a], capture_output=True, text=True, check=True).stdout.strip()
arms = {a: {"tree": g("rev-parse", f"{ref}:cases/{lib}/{a}")} for a in ("original", "py-opt", "rust", "py-twin")}
json.dump({"study_commit": g("rev-parse", ref), "arms": arms}, open(f"{stage}/SOURCE.json", "w"), indent=1)
PY
n=1
while [ "$n" -le "$runs" ]; do
  out="$root/bench/manifests/$lib/laptop-$n"
  rm -rf "$out"
  echo "== $lib run $n $(date -u +%H:%M:%S)"
  python3 "$clone/referee/__main__.py" bench --library "$lib" --arms-dir "$stage" --out "$out" --fast --environment laptop-fallback 2>&1 | grep -E "^(bench|ERROR)" || true
  rm -rf "$out/bench.log"
  [ "$n" -lt "$runs" ] && sleep 60
  n=$((n + 1))
done
