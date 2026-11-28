"""py-opt: Connection.send(Data(data=str)) leaves our_state ERROR; the original keeps SEND_BODY.

The original raises TypeError from b"".join() in send(), outside the try block, so
_process_error never runs. Data.data is documented as bytes, so this input is outside
the declared types.
"""
import subprocess, sys

ORIG = "/path/to/h11-orig/bin/python"
ARM = "/path/to/h11-pyopt/bin/python"

CODE = r'''
import h11
c = h11.Connection(h11.SERVER)
c.receive_data(b"GET / HTTP/1.1\r\nHost: a\r\n\r\n")
c.next_event(); c.next_event()
c.send(h11.Response(status_code=200, headers=[(b"Transfer-Encoding", b"chunked")]))
try:
    c.send(h11.Data(data="abc"))
    r = "no exception"
except Exception as e:
    r = type(e).__name__
print(r, c.our_state, c.their_state)
'''

def run(py):
    return subprocess.run([py, "-c", CODE], capture_output=True, text=True, cwd="/").stdout.strip()

if len(sys.argv) == 3:
    ORIG, ARM = sys.argv[1], sys.argv[2]
a, b = run(ORIG), run(ARM)
print("original:", a)
print("arm     :", b)
sys.exit(1 if a != b else 0)
