#!/bin/sh
# Full verdict on a submitted commit, run from a fresh clone of the locked referee tag.
# Usage: scripts/referee.sh <library> <arm> <commit>
# Only the orchestrator runs this. The exit code and verdict.json decide.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tag=$(sed -n 's/^tag: //p' "$root/oracle.lock")
commit=$(sed -n 's/^commit: //p' "$root/oracle.lock")
remote=$(sed -n 's/^remote: //p' "$root/oracle.lock")
clone="$HOME/.cache/rust-rewrite-study/referee/$tag"
[ -d "$clone/.git" ] || git -c advice.detachedHead=false clone -q --branch "$tag" "$remote" "$clone"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
out="$root/runs/logs/$1-$2-$(date -u +%Y%m%dT%H%M%SZ)"
status=0
python3 "$clone/referee/__main__.py" verdict --library "$1" --arm "$2" --study "$root" --commit "$3" \
  --lock-tag "$tag" --lock-commit "$commit" --out "$out" || status=$?
if [ -f "$out/verdict.json" ]; then
  id=$(sed -n 's/^ "id": "\(.*\)".*/\1/p' "$out/verdict.json")
  mkdir -p "$root/runs/verdicts"
  cp "$out/verdict.json" "$root/runs/verdicts/$1-$2-$id.json"
fi
exit $status
