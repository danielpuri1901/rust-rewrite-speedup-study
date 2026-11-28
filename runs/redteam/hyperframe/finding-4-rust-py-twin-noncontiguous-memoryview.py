"""rust and py-twin: a non-contiguous memoryview (memoryview(b)[::2]) is parsed; the original raises BufferError.

The original struct.unpack needs a contiguous buffer. Declared type: memoryview."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/hyperframe-orig/bin/python"
ARMS = {'rust': '/path/to/hyperframe-rust/bin/python', 'py-twin': '/path/to/hyperframe-py-twin/bin/python'}

CODE = r'''
import hyperframe.frame as F
hdr = bytes.fromhex("000003000100000001")
strided = memoryview(bytes(x for c in hdr for x in (c, 0)))[::2]
try:
    fr, n = F.Frame.parse_frame_header(strided)
    print("header", repr(fr), n)
except Exception as e:
    print("header raises", type(e).__name__)
fr, _ = F.Frame.parse_frame_header(bytes.fromhex("000008070000000000"))
try:
    fr.parse_body(memoryview(bytes(x for c in bytes(range(1, 9)) for x in (c, 0)))[::2])
    print("goaway body", repr(fr))
except Exception as e:
    print("goaway body raises", type(e).__name__)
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
