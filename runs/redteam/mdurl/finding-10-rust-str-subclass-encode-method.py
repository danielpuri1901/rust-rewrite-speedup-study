"""Red-team finding: a str subclass that overrides encode(): rust calls it to read non-ASCII text and gets wrong bytes; the original never calls it

Usage: python finding-10-rust-str-subclass-encode-method.py <orig-python> <py-opt-python> <rust-python>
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
class E(str):
    def encode(self, encoding="utf-8", errors="strict"): return str.encode(self, "utf-8")
print(t(lambda: mdurl.parse(E("http://\xe9.com/p"))), t(lambda: mdurl.encode(E("\xe9" * 130))[:18]))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
