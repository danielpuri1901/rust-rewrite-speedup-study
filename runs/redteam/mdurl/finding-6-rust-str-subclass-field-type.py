"""Red-team finding: parse of a str subclass whose strip and slicing keep the subclass: original fields have the subclass type, rust fields are str

Usage: python finding-6-rust-str-subclass-field-type.py <orig-python> <py-opt-python> <rust-python>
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
class S(str):
    def __getitem__(self, k): return S(str.__getitem__(self, k))
    def strip(self, *a): return S(str.strip(self, *a))
u = mdurl.parse(S("http://a.b/c"))
print([type(x).__name__ for x in u])
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
