"""Red-team finding: exclude given as a tuple of characters works in the original, TypeError in rust

Usage: python finding-3-rust-exclude-tuple.py <orig-python> <py-opt-python> <rust-python>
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
print(t(lambda: mdurl.decode("%2F", ("/",))), t(lambda: mdurl.encode("/", ("/",))))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
