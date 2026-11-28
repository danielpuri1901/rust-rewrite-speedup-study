"""rust: pickle.dumps and copy.deepcopy of any frame, or of frame.flags, and copy.copy(frame.flags) raise TypeError (cannot pickle 'Flags' object).

The original frames and Flags are plain Python objects and pickle fine. No unusual arguments."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/hyperframe-orig/bin/python"
ARMS = {'rust': '/path/to/hyperframe-rust/bin/python'}

CODE = r'''
import hyperframe.frame as F, copy, pickle
for f in (F.DataFrame(1, b"abc"), F.SettingsFrame(0, settings={1: 2}), F.PingFrame(0, opaque_data=b"12345678")):
    for name, fn in (("pickle", lambda x: pickle.loads(pickle.dumps(x))), ("deepcopy", copy.deepcopy)):
        try:
            print(type(f).__name__, name, fn(f).serialize().hex())
        except Exception as e:
            print(type(f).__name__, name, "raises", type(e).__name__)
try:
    print("flags pickle", sorted(pickle.loads(pickle.dumps(F.DataFrame(1, flags=["END_STREAM"]).flags))))
except Exception as e:
    print("flags pickle raises", type(e).__name__)
try:
    print("flags copy.copy", sorted(copy.copy(F.DataFrame(1, flags=["END_STREAM"]).flags)))
except Exception as e:
    print("flags copy.copy raises", type(e).__name__)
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
