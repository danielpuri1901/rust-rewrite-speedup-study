Public surface you must keep (module `mdurl`, distribution `mdurl`, version `0.1.2`):
- `decode(string: str, exclude: str = DECODE_DEFAULT_CHARS) -> str`
- `encode(string: str, exclude: str = ENCODE_DEFAULT_CHARS, *, keep_escaped: bool = True) -> str`
- `format(url: URL) -> str`
- `parse(url: URL | str, *, slashes_denote_host: bool = False) -> URL`
- `URL`: a NamedTuple with fields `protocol, slashes, auth, port, hostname, hash, search, pathname`. It must stay a tuple subclass named `URL` with `_fields`, `_asdict` and `_replace`.
- Constants `DECODE_DEFAULT_CHARS`, `DECODE_COMPONENT_CHARS`, `ENCODE_DEFAULT_CHARS`, `ENCODE_COMPONENT_CHARS`, and `__version__`, `__all__`.
- The upstream tests in `cases/mdurl/original/tests/` run unmodified against your arm. Read them.
- The referee compares return values, their type names, and exception class names with the original, on generated inputs: percent sequences that are valid, invalid or cut short, non-ASCII text, lone surrogates and surrogate pairs in `str`, odd `exclude` strings including non-ASCII characters, URLs with every kind of protocol, auth, host, port, path, query and fragment, and many calls in one process, so state that the original keeps between calls (its caches) is part of the behavior.

Workloads that will be timed (descriptions and a public sample only): `cases/mdurl/workloads-sample.json` has the descriptions and sample inputs. There are three workloads (`encode`, `decode`, `parse_format`), each one library call on one string, at three input lengths: about 32, 1,024 and 32,768 characters. Timed runs use fresh inputs of the same kind.
