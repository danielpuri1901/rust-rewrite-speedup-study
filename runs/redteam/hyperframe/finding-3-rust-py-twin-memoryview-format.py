"""rust and py-twin: parse_body and parse_frame_header with a memoryview whose format is not 'B'.

The original measures len() in items, so a memoryview cast to 'I' fails its length checks (InvalidFrameError). The port reads the raw bytes and parses the frame. parse_frame_header on a memoryview of array('H') gives InvalidFrameError in the original and TypeError in the port. Declared type: memoryview."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/hyperframe-orig/bin/python"
ARMS = {'rust': '/path/to/hyperframe-rust/bin/python', 'py-twin': '/path/to/hyperframe-py-twin/bin/python'}

CODE = r'''
import hyperframe.frame as F, array
def body(t, flags, raw):
    sid = 0 if t in (4, 6, 7) else 1
    fr, _ = F.Frame.parse_frame_header(len(raw).to_bytes(3, "big") + bytes([t, flags]) + sid.to_bytes(4, "big"))
    try:
        fr.parse_body(memoryview(raw).cast("I"))
        return repr(fr)
    except Exception as e:
        return "raises " + type(e).__name__
print("RstStream", body(3, 0, b"\x00\x00\x00\x08"))
print("Ping", body(6, 0, b"\x00" * 8))
print("GoAway", body(7, 0, bytes(range(12))))
print("Data padded", body(0, 0x08, b"\x00" * 8))
try:
    print("header", F.Frame.parse_frame_header(memoryview(array.array("H", [1, 2, 3, 4]))))
except Exception as e:
    print("header raises", type(e).__name__)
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
