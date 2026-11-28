"""rust: a slice with a positive step close to sys.maxsize raises IndexError; the original returns the first element.

slice.indices clamps the step to sys.maxsize, and start + step then overflows in Rust. Applies to get and del on SortedList, SortedKeyList, SortedSet and SortedDict views. Declared types (slice of ints)."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/sortedcontainers-orig/bin/python"
ARMS = {'rust': '/path/to/sortedcontainers-rust/bin/python'}

CODE = r'''
import sortedcontainers as sc, operator, sys
cases = [
    ("SortedList[3:40:2**63]", lambda: sc.SortedList(range(50))[3:40:2**63]),
    ("SortedList[31::sys.maxsize-1]", lambda: sc.SortedList(range(50))[31::sys.maxsize - 1]),
    ("SortedKeyList[3:40:2**64]", lambda: sc.SortedKeyList(range(50), key=operator.neg)[3:40:2**64]),
    ("SortedSet[3:40:10**30]", lambda: sc.SortedSet(range(50))[3:40:10**30]),
    ("SortedDict.keys()[3:40:2**63]", lambda: sc.SortedDict.fromkeys(range(50)).keys()[3:40:2**63]),
]
def delete():
    s = sc.SortedList(range(50)); del s[8::sys.maxsize - 1]; return len(s)
cases.append(("del SortedList[8::sys.maxsize-1] then len", delete))
for name, f in cases:
    try:
        print(name, "->", f())
    except Exception as e:
        print(name, "-> raises", type(e).__name__)
'''


def run(py):
    p = subprocess.run([py, "-I", "-c", CODE], capture_output=True, text=True, cwd="/")
    return (p.stdout + p.stderr.strip().splitlines()[-1:][0] if p.stderr.strip() else p.stdout).strip()


if len(sys.argv) >= 3:
    ORIG = sys.argv[1]
    ARMS = {"arm%d" % i: a for i, a in enumerate(sys.argv[2:], 1)}
want = run(ORIG)
print("original:", want)
bad = False
for name, py in ARMS.items():
    got = run(py)
    print(name + ":", got)
    bad |= got != want
sys.exit(1 if bad else 0)
