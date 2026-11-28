"""Red-team finding: the original calls bool() on slashes_denote_host twice per
parse and on keep_escaped once per character in encode; rust calls it once.
An int subclass whose __bool__ answers True only on its first call shows it.

Usage: python finding-11-rust-int-subclass-bool-evaluated-once.py <orig-python> <py-opt-python> <rust-python>
Exit 1 when the rust arm differs from the original.
"""
import subprocess
import sys

ARM = "rust"
SNIPPET = r'''
import mdurl
class FirstTrue(int):
    calls = 0
    def __bool__(self):
        type(self).calls += 1
        return type(self).calls == 1
def fresh():
    return type("F", (FirstTrue,), {"calls": 0})(1)
print(mdurl.parse("//host/p", slashes_denote_host=fresh()))
print(mdurl.encode("%41%41", keep_escaped=fresh()))
'''

orig, pyopt, rust = sys.argv[1:4]
out = {}
for name, exe in (("original", orig), ("py-opt", pyopt), ("rust", rust)):
    out[name] = subprocess.run([exe, "-I", "-c", SNIPPET], capture_output=True, text=True).stdout.strip()
    print(name.ljust(9), out[name])
sys.exit(1 if out[ARM] != out["original"] else 0)
