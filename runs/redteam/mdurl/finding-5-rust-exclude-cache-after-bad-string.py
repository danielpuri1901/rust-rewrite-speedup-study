"""Red-team finding: a call with a non-str string and a non-ASCII exclude primes the original cache; the next call with only str arguments then differs

Usage: python finding-5-rust-exclude-cache-after-bad-string.py <orig-python> <py-opt-python> <rust-python>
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
print(t(lambda: mdurl.encode(b"a", "\xe9")), t(lambda: mdurl.encode("a", "\xe9")), t(lambda: mdurl.decode(b"a", "q\xe9")), t(lambda: mdurl.decode("%71", "q\xe9")))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
