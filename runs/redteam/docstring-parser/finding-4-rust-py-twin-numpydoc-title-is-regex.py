"""rust and py-twin: NumpydocParser section titles are regex in the original, plain strings in the port.

'Notes (x)' never matches its own header in the original; 'A.B' matches 'AxB' and raises KeyError. Declared types."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/docstring-parser-orig/bin/python"
ARMS = {'rust': '/path/to/docstring-parser-rust/bin/python', 'py-twin': '/path/to/docstring-parser-py-twin/bin/python'}

CODE = r'''
from docstring_parser import numpydoc
for title, text in [("Notes (x)", "Short.\n\nNotes (x)\n---------\nbody"), ("A.B", "Short.\n\nAxB\n---\nbody")]:
    try:
        d = numpydoc.NumpydocParser([numpydoc.Section(title, "notes")]).parse(text)
        print(repr(title), repr(d.long_description), [(type(m).__name__, m.args) for m in d.meta])
    except Exception as e:
        print(repr(title), "raises", type(e).__name__)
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
