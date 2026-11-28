"""py-opt: SettingsFrame.parse_body on an empty non-contiguous memoryview raises BufferError; the original accepts it (settings={}).

Declared type: memoryview."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/hyperframe-orig/bin/python"
ARMS = {'py-opt': '/path/to/hyperframe-py-opt/bin/python'}

CODE = r'''
import hyperframe.frame as F
fr, _ = F.Frame.parse_frame_header(bytes.fromhex("000000040000000000"))
try:
    fr.parse_body(memoryview(b"")[::2])
    print("ok", repr(fr))
except Exception as e:
    print("raises", type(e).__name__)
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
