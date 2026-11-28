"""rust and py-twin: GoogleParser section titles are regex in the original (titles_re), plain strings in the port.

A title 'Note.' matches the line 'NoteX:' in the original and ends the description. Declared types (Section(title: str, ...))."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/docstring-parser-orig/bin/python"
ARMS = {'rust': '/path/to/docstring-parser-rust/bin/python', 'py-twin': '/path/to/docstring-parser-py-twin/bin/python'}

CODE = r'''
from docstring_parser import google
G, ST = google.Section, google.SectionType
for title, text in [("Note.", "Short.\n\nNoteX:\n    body text"), ("Args?", "Short.\n\nArg:\n    x: y"), ("A|B", "Short.\n\nB:\n    body"), ("Notes (x)", "Short.\n\nNotes (x):\n    body")]:
    d = google.GoogleParser([G(title, "note", ST.SINGULAR)]).parse(text)
    print(repr(title), repr(d.long_description), [(type(m).__name__, m.args) for m in d.meta])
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
