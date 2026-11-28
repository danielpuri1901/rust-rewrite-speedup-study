"""Red-team finding: encode and decode read a str subclass through len() and indexing in the original; rust reads the raw buffer

Usage: python finding-9-rust-str-subclass-len-getitem.py <orig-python> <py-opt-python> <rust-python>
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
class L(str):
    def __len__(self): return 0
class G(str):
    def __getitem__(self, k): return str.__getitem__(self, k).upper()
print(t(lambda: mdurl.encode(L("a b"))), t(lambda: mdurl.encode(G("a b"))), t(lambda: mdurl.decode("%2f%41", G("/a"))))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
