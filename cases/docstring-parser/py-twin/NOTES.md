# py-twin of docstring-parser: map to the Rust arm

The Python layer (`__init__.py`, `attrdoc.py`, `common.py`, `epydoc.py`, `google.py`, `numpydoc.py`, `parser.py`, `rest.py`, `util.py`, `py.typed`) is a byte-identical copy of `cases/docstring-parser/rust/python/docstring_parser/`.
`docstring_parser/_core.py` takes the place of the extension module and mirrors `cases/docstring-parser/rust/src/lib.rs`.

## Rust item to Python item (all in `_core.py`)

- `struct Cls`, `static CLS`, `fn cls`: class `Cls` (with `__slots__`) and module global `CLS`.
- `enum E`, `type R`, `fn to_py`: no type; `E::Parse` is `raise CLS.perr(msg)`, `E::Index` is the `IndexError` of `args[0]`, `E::Py` is a normal Python exception.
- `static BASE`, `static HIT`, `fn in_block`, `fn pstr`: no counterpart (see below).
- `fn sur`: `sur` (returns `False`). `fn unsur`: `unsur` (returns its argument).
- `fn repr`: builtin `repr`.
- `fn is_space`: `is_space` (`str.isspace`).
- `fn is_word`: `is_word` (ASCII test, else `str.isalnum`).
- `re!` pattern `word_class`: `str.isalnum` (CPython 3.13 uses the Unicode 15.1 tables that the Rust class pins with `\p{Age=V15_1}`).
- `fn strip`: `strip`.
- `fn clean_str`: `clean_str`.
- `fn expandtabs`: `expandtabs` (hand loop, same as Rust).
- `fn cleandoc`: `cleandoc` (hand loop, same as Rust).
- `fn find_sub`: `find_sub`.
- `fn splitlines`: `splitlines` (hand loop over the same break table).
- `fn line_starts`: `line_starts` (hand loop).
- `fn line_end`: `line_end`.
- `fn first_char`: `first_char(s, p)`.
- `enum M`: tagged lists `[M_META, ...]`, `[M_PARAM, ...]`, `[M_RET, ...]`, `[M_RAISE, ...]`, `[M_DEP, ...]`, `[M_EX, ...]`, `[M_OBJ, obj]`.
- `struct Desc`: class `Desc` (with `__slots__`).
- `fn split_desc`: `split_desc`.
- `fn mk_list`: none (the args list is already a Python list).
- `fn fill`: inlined in `meta_obj` (`cls.__new__(cls)` then attribute stores in `__init__` order).
- `fn meta_obj`: `meta_obj`.
- `fn build_doc`: `build_doc`.
- `PARAM_KW`, `RAISES_KW`, `DEPRECATION_KW`, `RETURNS_KW`, `YIELDS_KW`, `EXAMPLES_KW`: tuples of the same names.
- `fn has`: the `in` operator on those tuples (linear scan, same as Rust).
- `re!` macro patterns `google_typed_arg`, `rest_deprecation`, `epy_param`, `epy_attr`, `epy_raise`, `epy_return`, `epy_meta`: `_google_typed_arg`, `_rest_deprecation`, `_epy_param`, `_epy_attr`, `_epy_raise`, `_epy_return`, `_epy_meta` (`re` with the same patterns, used with `.search` like `Regex::captures`).
- `fn defaults_to`: `defaults_to`.
- `struct GSection`: the `(title, key, type)` tuple from `google._spec`.
- `fn multiple_pattern`: `multiple_pattern`.
- `fn g_single`: `g_single`.
- `fn typed_arg`: `typed_arg` (same fast path, then the regex).
- `fn arg_desc_default`: `arg_desc_default`.
- `fn g_multi`: `g_multi`.
- `fn g_build_meta`: `g_build_meta`.
- `fn google_impl`: `google_impl`.
- `fn g_chunk`: `g_chunk` (the `GSection` is a `(title, key, type)` tuple).
- `fn google_finish`: `google_finish`.
- `fn google_parse`: `google_parse`.
- `fn np_header`: `np_header`.
- `fn param_key`: `param_key`.
- `fn default_in_desc`: `default_in_desc` (same hand matcher, closure `value`).
- `fn np_param`: `np_param`.
- `fn dedent`: `dedent`.
- `fn np_section`: `np_section`.
- `fn numpy_section`: `numpy_section`.
- `fn numpy_parse`: `numpy_parse`.
- `fn np_finish`: `np_finish`.
- `fn numpy_finish`: `numpy_finish`.
- `fn rest_build`: `rest_build`.
- `fn lead_chunks`: `lead_chunks`.
- `fn desc_fix`: `desc_fix`.
- `fn rest_impl`: `rest_impl`.
- `fn rest_parse`: `rest_parse`.
- `fn epy_impl` (with inner `Tok`, `Info`, `slot`): `epy_impl` (Tok is a tuple, Info is a list `[ty, desc, gen]`, `slot` is a closure).
- `fn epydoc_parse`: `epydoc_parse`.
- `fn ostr`: `ostr`.
- `fn truthy`: `truthy`.
- `fn attr_text`: `text_of(value)`; the caller reads the attribute.
- `fn head_parts`: `head_parts`.
- `fn rest_compose`: `rest_compose`.
- `fn pd`: `pd`.
- `fn arg0`: `arg0`.
- `fn meta_title`: `meta_title`.
- `fn google_compose`: `google_compose`.
- `fn numpy_compose`: `numpy_compose`.
- `fn epydoc_compose`: `epydoc_compose`.
- `fn init`: `init` (first call wins, like `GILOnceCell::set`).
- `#[pymodule] fn _core`: the module `_core.py` itself.

## Where the twin differs and why

- Lone surrogates: the Rust arm maps them to a free private-use block when strings cross into Rust (`common._call`, `BASE`, `HIT`, `pstr`, `ostr`, `sur`, `unsur`) and maps them back in the results. A Rust string cannot hold a surrogate; a Python string can. The twin keeps plain Python strings, so this mapping has no Python counterpart. `common._call` is copied unchanged: its first call never raises `UnicodeEncodeError` in the twin, so `sur` and `unsur` are stubs that the twin never reaches.
- `_rest_deprecation` keeps the Rust pattern with explicit classes (`[vV]`, `[0-9a-zA-Z.İıſK]`) and no `(?i)`. The Rust `\d` with `\p{Age=V15_1}` is Python's `\d` on CPython 3.13.
- `attr_text(obj, name)` reads an attribute by a name passed in. The source policy forbids `getattr` with a computed name, so each caller reads the attribute with a literal name and passes the value to `text_of`.
- Byte offsets become string indices. Python strings index by code point, so the Rust `char_indices` tables in `default_in_desc` are not needed: `chars[i]` is `v[i]` and `off(i)` is `i`.
- `numpy_parse` compares the first character of a title with the character at the line start; Rust compares first bytes. Both are only a filter before `np_header`, so the result is the same.
- `cleandoc` splits the text into a list once and walks it twice; Rust walks a lazy `split('\n')` iterator twice. Python has no lazy split in the standard library.
- `find_sub` uses `str.find`; Rust uses a naive `windows().position()`. A hand-written substring loop in Python has no meaning beyond what `str.find` gives.
- `str` library calls stand in for the Rust `str` library calls with the same meaning: `trim_matches(is_space)` is `strip()`, `trim_start_matches(' ')` is `lstrip(' ')`, `split(is_space).filter(non-empty)` is `split()`, `rmatch_indices(ch)` is a `rfind` loop, `starts_with` at an offset is `startswith(s, pos)`.
- The regexes compile at import; Rust compiles each one on first use (`OnceLock`). Python has no lazy compile without a wrapper call on every use.
- Pattern classes `[\s\x1c-\x1f]` are kept as in Rust, although `\s` in `re` already contains `\x1c-\x1f`.
- Rust copies strings and lists between Rust and Python (`mk_list`, `extract`). The twin has no such boundary, so it passes the same objects through.
- Errors use Python exceptions instead of `Result` values; each error is raised at the point where Rust returns `Err`.
