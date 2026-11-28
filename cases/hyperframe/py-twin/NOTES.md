# hyperframe py-twin

This arm is pure Python that follows the accepted Rust arm (`cases/hyperframe/rust/`).
The Rust arm's Python layer (`__init__.py`, `exceptions.py`, `flags.py`, `frame.py`, `py.typed`) is copied unchanged.
`src/hyperframe/_core.py` takes the place of the extension `hyperframe._core` (`src/lib.rs`) and offers the same names.

## Rust item to Python item

All Python names are in `src/hyperframe/_core.py` unless stated.

- `struct State` + `static STATE: GILOnceCell` -> module globals `_flags_cls`, `_invalid_data`, `_invalid_frame`, `_invalid_padding`, `_unknown_frame`, `_struct_error`, `_frames`, `_ext_cls`, `_flag_cls`, `_classes`, `_frame_new`, guarded by `_state_set`
- `fn st` -> direct reads of the module globals
- `fn raise` -> calling the exception class (`_invalid_padding(msg)` and others)
- `fn invalid_frame` -> `invalid_frame`
- `fn invalid_data` -> `invalid_data`
- `fn struct_err` -> `struct_err`
- `fn small_int` -> `small_int`
- `fn pack_uint` -> `pack_uint`
- `fn pack_u8`, `fn pack_u16`, `fn pack_u32` -> `pack_u8`, `pack_u16`, `pack_u32`
- `fn and_mask` -> `and_mask`
- `fn shr_mask` -> `shr_mask`
- `struct FlagsBase` (pyclass) -> `class FlagsBase` with `__slots__ = ("_valid_flags", "_flags")`
- `FlagsBase::new` -> `FlagsBase.__init__`
- `FlagsBase::__repr__`, `__contains__`, `__iter__`, `__len__`, `discard`, `add` -> methods of the same names
- `FlagsBase::_valid_flags`, `FlagsBase::_flags` (getters) -> the slots of the same names
- `fn flags_add` -> `flags_add`
- `fn flag_in` -> `flag_in`
- `fn flag_add` -> `flag_add`
- `fn unpack2` -> `unpack2`
- `fn norm` -> `norm`
- `fn buffer_bytes` -> `buffer_bytes`
- `PyBuffer::<u8>::get(obj)` + `to_vec` (used by `buffer_bytes` and `join_item`) -> `u8_buffer`
- `enum Data` -> `class Data` with a `mem` tag (`Data::Mem` when True, `Data::Obj` when False)
- `Data::new` -> `data_new`
- `Data::len`, `slice_obj`, `raw`, `raw_full`, `tobytes`, `tobytes_full`, `sub` -> methods of the same names on `Data`
- `struct Raw` -> a `bytes` object; `Raw::n` -> `len(r)`
- `Raw::u16`, `Raw::u32` -> `u16(r, i)`, `u32(r, i)`
- `fn len_minus` -> `len_minus`
- `fn check_pad` -> `check_pad`
- `fn parse_padding` -> `parse_padding`
- `fn parse_priority` -> `parse_priority`
- `fn join_item` -> `join_item`
- `fn padding_prefix` -> `padding_prefix`
- `fn pad_count` -> `pad_count`
- `fn priority_bytes` -> `priority_bytes`
- `fn to_bytes` -> `bytes(...)` at the call site
- `fn header_plus` -> `header_plus`
- `fn make_header` -> `make_header`
- `struct FrameBase` (pyclass) -> `class FrameBase` with `__slots__ = ()`
- `FrameBase::new` -> the default `object.__new__`
- `fn base_init` -> `base_init`
- `fn parse_flags` -> `parse_flags`
- `fn set_defaults` -> `set_defaults`
- `macro set!` -> plain attribute assignment
- `FrameBase::_frame_init`, `_data_init`, `_headers_init`, `_priority_init`, `_rst_init`, `_settings_init`, `_push_init`, `_ping_init`, `_goaway_init`, `_window_init`, `_cont_init`, `_altsvc_init`, `_ext_init` -> `FrameBase` methods of the same names
- `FrameBase::_not_implemented`, `_parse_flags`, `_serialize`, `_ext_serialize`, `_serialize_padding_data`, `_parse_padding_data`, `_serialize_priority_data`, `_parse_priority_data`, `_flow_controlled_length` -> `FrameBase` methods of the same names
- `FrameBase::_data_serialize_body`, `_data_parse_body`, `_priority_parse_body`, `_rst_serialize_body`, `_rst_parse_body`, `_settings_serialize_body`, `_settings_parse_body`, `_push_serialize_body`, `_push_parse_body`, `_ping_serialize_body`, `_ping_parse_body`, `_goaway_serialize_body`, `_goaway_parse_body`, `_window_serialize_body`, `_window_parse_body`, `_headers_serialize_body`, `_headers_parse_body`, `_cont_serialize_body`, `_cont_parse_body`, `_altsvc_serialize_body`, `_altsvc_parse_body`, `_ext_parse_body` -> `FrameBase` methods of the same names
- the `push` closure in `_settings_serialize_body` -> module function `_settings_push(out, k, v)`
- `fn parse_frame_header` (pyfunction) -> `parse_frame_header`
- `fn init` (pyfunction) -> `init`
- `#[pymodule] fn _core` -> the module `hyperframe._core` itself

## Where the twin differs and why

- State: a `GILOnceCell` static has no Python form. The twin uses module globals that `init` sets once (`global` statement); a second `init` call is ignored, as in Rust.
- `FlagsBase` builds its sets in `__init__`, not in `__new__`. A pyclass must use `#[new]`; in Python `__init__` is the plain form and gives the same results for `Flags(...)` and `_from_iterable`.
- `FlagsBase` fields: Rust keeps two private struct fields and exposes read-only getters `_valid_flags` and `_flags`. The twin stores the sets in slots with those names, so they can be reassigned from Python. The internal code reads the slots directly, as Rust reads the fields.
- `FrameBase::new` accepts any arguments because a pyclass needs a constructor. Python's default `object.__new__` already does this for classes that define `__init__`, so the twin does not define `__new__`; `init` stores `FrameBase.__new__` as `_frame_new`, like Rust.
- `Raw` (a fixed 8-byte array plus a length) is a `bytes` slice in the twin; the length check `r.n != k` becomes `len(r) != k`. Big-endian reads use `int.from_bytes(..., "big")` where Rust uses `from_be_bytes`, and shifts where Rust uses shifts.
- Byte output: Rust fills a `Vec<u8>` or a fixed array and copies it into a `bytes` object. The twin fills a `bytearray` and returns `bytes(out)`; `out.resize(len + n, 0)` becomes `out += bytes(n)`; `u32::to_be_bytes` becomes `int.to_bytes(4, "big")`.
- `base_init` has one loop over `flags`: the Rust fast path for an exact tuple and its general path have the same body in Python.
- `small_int` returns the object itself (an `int` or `bool` in i64 range) instead of a Rust `i64`; the arithmetic that follows gives the same `int` results.
- `pack_uint` uses `operator.index`, which matches pyo3's `extract::<u64>` (exact value for `int` and `int` subclasses, `__index__` for other objects); the range check replaces the u64 overflow.
- `u8_buffer` copies pyo3's format rule for `PyBuffer::<u8>`: item size 1 and format `B` or `c`, with an optional `@=<>!` prefix. So, as in the Rust arm, a header in a signed-byte (`b`) memoryview raises `TypeError`, where the original accepts it.
- `_ping_serialize_body` swallows any `Exception` from the `__iadd__` lookup, as Rust ignores every error of `getattr`.
- Class hierarchy: like the Rust arm, every frame class has `FrameBase` in its MRO, and `Flags` has `FlagsBase`.

Speed on this laptop (fast check `--timing`, Python 3.13): the twin takes about 1.5 to 1.8 times the original's time on every workload; most of the cost is the extra Python call layers of the Rust design. Import time is about the same as the original's (0.022 s against 0.025 s).
