"""rust and py-twin: GoogleParser(title_colon=False) with a title that ends in a space.

The original matches 'Args ' on the line 'Args '; the port strips trailing blanks from the line first and never matches. Declared types."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/docstring-parser-orig/bin/python"
ARMS = {'rust': '/path/to/docstring-parser-rust/bin/python', 'py-twin': '/path/to/docstring-parser-py-twin/bin/python'}

CODE = r'''
from docstring_parser import google
G, ST = google.Section, google.SectionType
d = google.GoogleParser([G("Args ", "param", ST.MULTIPLE)], title_colon=False).parse("Short.\n\nArgs \n    x: y")
print(repr(d.long_description), [(type(m).__name__, m.args, m.description) for m in d.meta])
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
