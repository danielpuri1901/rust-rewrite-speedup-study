"""rust: ReST ':deprecated:' version with U+0130 or U+0131 is not recognized.

The original regex uses re.I, where [a-z] matches U+0130 and U+0131. Rust regex simple case folding does not. Declared types."""
import subprocess, sys

# Interpreter paths. Edit these, or pass: ORIG ARM [ARM ...] on the command line.
ORIG = "/path/to/docstring-parser-orig/bin/python"
ARMS = {'rust': '/path/to/docstring-parser-rust/bin/python'}

CODE = r'''
import docstring_parser as dp
for ch in ("İ", "ı"):
    d = dp.parse("Short.\n\n:deprecated: 1." + ch + "0 reason", dp.DocstringStyle.REST)
    print(ascii(ch), ascii(d.deprecation.version), ascii(d.deprecation.description))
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
