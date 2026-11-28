# py-twin notes for mdurl

All logic lives in `src/mdurl/_core.py`, which mirrors `cases/mdurl/rust/src/lib.rs` function by function.
The other modules re-export from `_core` like the Rust arm's Python wrappers, and `__init__.py` deletes the `_core` name so that the public names match the original.

## Function map (Rust in lib.rs, then Python in _core.py)

- `table` -> `table`
- `ENCODE_BASE`, `ENCODE_DEFAULT_TABLE`, `DECODE_BASE`, `DECODE_DEFAULT_TABLE` -> same names (lists of 128 bools)
- `ENCODE_SEEN`, `DECODE_SEEN` -> same names (sets of exclude bytes)
- `URL_CLS`, `TUPLE_NEW`, `_setup` -> `from mdurl._url import URL` and `_tuple_new = tuple.__new__`
- `wtf8` -> `wtf8`
- `mkstr` -> `mkstr`
- `is_ascii_space` -> `is_ascii_space`
- `is_space_cp` -> `is_space_cp`
- `exclude_table` -> `exclude_table`
- `pct_table`, `PCT` -> `pct_table`, `PCT`
- `pct` -> inlined as `out += PCT[c]`
- `ascii_str` -> `ascii_str`
- `is_hex_cp` -> `is_hex_cp`
- `encode_units` -> `encode_units`
- `encode` -> `encode`
- `hexval_table`, `HEXVAL` -> `hexval_table`, `HEXVAL`
- `triple` -> `triple`
- `Sink`, `StrSink`, `ByteSink` -> one `bytearray` sink (`copy` is `out += b[a:b]`, `ascii` is `out.append(c)`, `ch` is `out += chr(c).encode()`)
- `emit` -> `emit`
- `decode_run` -> `decode_run`
- `decode_core` -> `decode_core`
- `decode` -> `decode`
- `Unit`, `Unit::cp` -> the units are ints already (`bytes` or a `list` of code points)
- `Span`, `Parsed` -> `(start, end)` tuples, class `Parsed` with `__slots__`
- `is_ascii_cp` -> inlined as `u[i] == 0x..`
- `is_non_host` -> `is_non_host`
- `is_host_char` -> `is_host_char`
- `is_proto_char` -> `is_proto_char`
- `SLASHED`, `is_slashed` -> `SLASHED`, `is_slashed`
- `find` -> `find`
- `tail` -> `tail`
- `parse_impl` -> `parse_impl` (the `user_at_host` closure is a nested function)
- `url_cls` -> not needed, `URL` is imported
- `Src`, `Src::cut` -> `cut` on a `str`
- `parse` -> `parse`
- `add_text` -> `add_text`
- `format_url` -> `format`
- `u8::is_ascii_alphanumeric`, `u8::is_ascii_hexdigit`, `u8::is_ascii_digit` (Rust std) -> `is_ascii_alphanumeric`, `is_ascii_hexdigit`, `is_ascii_digit`

## Where the twin differs and why

- UTF-32 units: Rust reads a non-ASCII `str` as `encode("utf-32-le")` bytes cut into 4-byte chunks. Python uses `list(map(ord, s))`, which gives the same code points without a native-endian array.
- `find`: Rust scans 16 units, then blocks of 64 for vectorization. Python has no SIMD form, so `find` calls `bytes.index` or `list.index`, the plain stdlib "first match" scan.
- Rust iterator chains (`.find`, `.rev().find`, `.any`, `.all`, `.take_while`) become generator expressions with `next`, `any` and `all`, or a plain loop.
- Sinks: Rust needs `StrSink` because a Rust `String` must be valid UTF-8 and `ByteSink` for input with lone surrogates. Python has one `bytearray` sink for both and decodes it with "surrogatepass" at the end.
- `wtf8`: Rust borrows the UTF-8 buffer when the `str` has no lone surrogates. Python always calls `encode("utf-8", "surrogatepass")`.
- `parse` rebuilt string: Rust has two branches (ASCII text and `PyString`). In Python both are `str` slicing and concatenation, so there is one branch.
- Default arguments: pyo3 uses `None` for an omitted argument. The twin keeps the original's defaults in the signature. An omitted `exclude` is detected by identity with the default constant and uses the prebuilt default table, as Rust does for `None`.
- Argument types: pyo3 rejects a non-`str` `string` or `exclude` with `TypeError`. The twin raises the same class with `isinstance`.
- Tables: Rust builds them at compile time (`const fn`). Python builds them once at import.
- Output buffers: Rust preallocates with `Vec::with_capacity`. Python `bytearray` has no capacity hint.
- Locks: Rust guards the `SEEN` sets with a `Mutex`. Python needs none.
