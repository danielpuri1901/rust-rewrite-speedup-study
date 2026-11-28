"""rust and py-twin: every frame class, the Padding and Priority mixins and Flags get an extra base class (FrameBase, FlagsBase).

The original Frame, Padding and Priority derive from object only; Flags from MutableSet only. No unusual arguments."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/hyperframe-orig/bin/python"
ARMS = {'rust': '/path/to/hyperframe-rust/bin/python', 'py-twin': '/path/to/hyperframe-py-twin/bin/python'}

CODE = r'''
import hyperframe.frame as F, hyperframe.flags as FL
for c in (F.Frame, F.Padding, F.Priority, F.DataFrame, F.HeadersFrame, FL.Flags):
    print(c.__name__, [b.__name__ for b in c.__mro__])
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
