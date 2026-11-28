#!/bin/sh
# Fast check for implementers: upstream tests and the public fuzz seeds against your working tree.
# Usage, from the root of your worktree: scripts/fast-check.sh <library> <arm> [--timing]
# With --timing it also runs the timing checks of the full referee (about two minutes more).
# It prints at most ten lines. A pass here is not an acceptance; the full referee uses seeds you have not seen.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
tag=$(sed -n 's/^tag: //p' "$root/oracle.lock")
remote=$(sed -n 's/^remote: //p' "$root/oracle.lock")
clone="$HOME/.cache/rust-rewrite-study/referee/$tag"
[ -d "$clone/.git" ] || git -c advice.detachedHead=false clone -q --branch "$tag" "$remote" "$clone"
export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
out="${TMPDIR:-/tmp}/fast-check-$1-$2-$$"
library=$1
arm=$2
shift 2
python3 "$clone/referee/__main__.py" verdict --library "$library" --arm "$arm" --study "$root" --out "$out" "$@"
