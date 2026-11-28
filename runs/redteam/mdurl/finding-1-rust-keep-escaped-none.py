"""Red-team finding: encode with keep_escaped=None keeps escapes (original treats None as false)

Usage: python finding-1-rust-keep-escaped-none.py <orig-python> <py-opt-python> <rust-python>
Each interpreter must have its arm of mdurl installed. Exit 1 when the
rust arm differs from the original.
"""
import subprocess
import sys

ARM = "rust"
SNIPPET = r'''
import mdurl
def t(f):
    try:
        r = f()
        return (type(r).__name__, r)
    except Exception as e:
        return ("raises", type(e).__name__)
print(t(lambda: mdurl.encode("%41", keep_escaped=None)))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
