# mdurl red-team sweep findings

Run each script as `python finding-<n>-*.py <orig-python> <py-opt-python> <rust-python>`.
A script exits 1 when the named arm differs from the original.
All findings are in the rust arm. The py-opt arm matched the original on every case.
"Documented types" means the input uses only the types in the signatures: `str`, `bool`, `URL`. A `str` subclass counts as `str`.

| Finding | Arm | Input | Expected (original) | Got | Documented types |
|---|---|---|---|---|---|
| 1 | rust | `encode("%41", keep_escaped=None)` | `'%2541'` | `'%41'` | no (`None` for `bool`) |
| 2 | rust | `decode("%2F", None)` twice; `encode("/", None)` twice | TypeError, then `'/'`; TypeError, then `'%2F'` | `'%2F'`, `'%2F'`; `'/'`, `'/'` | no (`None` for `str`) |
| 3 | rust | `decode("%2F", ("/",))`, `encode("/", ("/",))` | `'%2F'`, `'/'` | TypeError, TypeError | no (tuple for `str`) |
| 4 | rust | `parse(b"http://a")`, `parse(bytearray(b"x"), slashes_denote_host=True)` | TypeError | AttributeError | no (bytes) |
| 5 | rust | `encode(b"a", "é")` then `encode("a", "é")`; same for `decode` | IndexError, then `'a'` | TypeError, then IndexError | first call no, second call yes |
| 6 | rust | `parse(S("http://a.b/c"))`, `S` is a `str` subclass whose `strip` and slicing return `S` | hostname and pathname of type `S` | type `str` | yes (`str` subclass) |
| 7 | rust | `parse(NS(" http://a "))`, `NS.strip` returns the text unchanged | pathname `' http://a '`, no protocol | protocol `'http:'`, hostname `'a'` | yes (`str` subclass) |
| 8 | rust | `encode("", keep_escaped=obj)`, `bool(obj)` raises | `''` | ValueError | no (object for `bool`) |
| 9 | rust | `encode(L("a b"))` with `L.__len__` returning 0; `encode(G("a b"))` and `decode("%2f%41", G("/a"))` with `G.__getitem__` returning upper case | `''`, `'A%20B'`, `'%2F%41'` | `'a%20b'`, `'a%20b'`, `'%2FA'` | yes (`str` subclass) |
| 11 | rust | `parse("//host/p", slashes_denote_host=F(1))`, `encode("%41%41", keep_escaped=F(1))`, `F` is an `int` subclass whose `__bool__` is True only on the first call | pathname `'//host/p'`; `'%41%2541'` | hostname `'host'`, pathname `'/p'`; `'%41%41'` | no (`int` subclass for `bool`; `bool` cannot be subclassed) |
| 10 | rust | `parse(E("http://é.com/p"))`, `encode(E("é" * 130))`, `E.encode` ignores its arguments and returns UTF-8 | hostname `'é.com'`; `'%C3%A9...'` | pathname `'htt'`, no host; `'%F0%BA%A7%83...'` | yes (`str` subclass) |
