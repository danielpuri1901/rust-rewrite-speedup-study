"""rust: parse() of a str that holds a lone surrogate raises UnicodeEncodeError; the original parses it.

The PyO3 layer converts the str to UTF-8. Input type is a plain str (declared type)."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/docstring-parser-orig/bin/python"
ARMS = {'rust': '/path/to/docstring-parser-rust/bin/python'}

CODE = r'''
import docstring_parser as dp
text = "Short.\n\n:param x: " + chr(0xD800) + " y"
try:
    d = dp.parse(text, dp.DocstringStyle.REST)
    print("ok", ascii(d.params[0].description))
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
