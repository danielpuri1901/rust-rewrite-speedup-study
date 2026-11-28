# hyperframe py-twin

This arm is pure Python that follows the accepted Rust arm (`cases/hyperframe/rust/`, attempt 2).
The Rust arm's Python layer (`__init__.py`, `exceptions.py`, `flags.py`, `frame.py`, `py.typed`) is copied unchanged.
`src/hyperframe/_core.py` takes the place of the extension `hyperframe._core` (`src/lib.rs`) and offers the same names.
As in the Rust arm, `Frame`, the mixins `Padding` and `Priority`, and `Flags` are plain Python classes that keep their state in the instance `__dict__`; each method passes `self` to a function of `_core`.

## Rust item to Python item

All Python names are in `src/hyperframe/_core.py` unless stated.

- `macro set!` -> plain attribute assignment
- `type B` -> no type; plain arguments
- `struct State` + `static STATE: GILOnceCell` -> module globals `_flags_cls`, `_invalid_data`, `_invalid_frame`, `_invalid_padding`, `_unknown_frame`, `_struct_error`, `_unpack`, `_frames`, `_ext_cls`, `_flag_cls`, `_classes`, `_frame_new`, guarded by `_state_set`
- `fn st` -> direct reads of the module globals
- `fn raise` -> calling the exception class (`_invalid_padding(msg)` and others)
- `fn invalid_frame`, `fn invalid_data`, `fn struct_err` -> functions of the same names
- `fn small_int` -> `small_int`
- `fn pack_uint` -> `pack_uint`
- `fn pack_u8`, `fn pack_u16`, `fn pack_u32` -> `pack_u8`, `pack_u16`, `pack_u32`
- `fn and_mask` -> `and_mask`
- `fn shr_mask` -> `shr_mask`
- `fn flag_set` -> `flag_set`
- `fn add_checked` -> `add_checked`
- `fn flags_init` (pyfunction) -> `flags_init`
- `fn flags_add` (pyfunction) -> `flags_add`
- `fn flag_in` -> `flag_in`
- `fn flag_add` -> `flag_add`
- `fn unpack2` -> `unpack2`
- `fn norm` -> `norm`
- `fn plain_view` -> `plain_view`
- `fn struct_view` -> `struct_view`
- `enum Data` -> `class Data` with a `mem` tag (`Data::Mem` when True, `Data::Obj` when False)
- `struct Raw` -> a `bytes` object of exactly the struct size
- `Raw::from_slice` -> slicing; `Raw::u16`, `Raw::u32` -> `u16(r, i)`, `u32(r, i)`
- `Data::new` -> `data_new`
- `Data::len`, `slice_obj`, `raw`, `raw_full`, `tobytes`, `tobytes_full`, `sub` -> methods of the same names on `Data`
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
- `fn base_init` -> `base_init`
- `fn parse_flags` (pyfunction) -> `parse_flags`
- `fn set_defaults` -> `set_defaults`
- `fn frame_init`, `data_init`, `headers_init`, `priority_init`, `rst_init`, `settings_init`, `push_init`, `ping_init`, `goaway_init`, `window_init`, `cont_init`, `altsvc_init`, `ext_init` -> functions of the same names
- `fn serialize`, `ext_serialize`, `serialize_padding_data`, `parse_padding_data`, `serialize_priority_data`, `parse_priority_data`, `flow_controlled_length` -> functions of the same names
- `fn data_serialize_body`, `data_parse_body`, `priority_parse_body`, `rst_serialize_body`, `rst_parse_body`, `settings_serialize_body`, `settings_parse_body`, `push_serialize_body`, `push_parse_body`, `ping_serialize_body`, `ping_parse_body`, `goaway_serialize_body`, `goaway_parse_body`, `window_serialize_body`, `window_parse_body`, `headers_serialize_body`, `headers_parse_body`, `cont_serialize_body`, `cont_parse_body`, `altsvc_serialize_body`, `altsvc_parse_body`, `ext_parse_body` -> functions of the same names
- the `push` closure in `settings_serialize_body` -> module function `_settings_push(out, k, v)`
- `fn parse_frame_header` (pyfunction) -> `parse_frame_header`
- `fn init` (pyfunction) -> `init`
- `#[pymodule] fn _core` -> the module `hyperframe._core` itself

## Where the twin differs and why

- State: a `GILOnceCell` static has no Python form. The twin uses module globals that `init` sets once (`global` statement); a second `init` call is ignored, as in Rust.
- `small_int` returns an exact `int` (the value of an `int` subclass through `int.__index__`), as Rust reads the raw value into an `i64`; the arithmetic that follows gives the same results.
- `pack_uint` uses `operator.index`, which matches pyo3's `extract::<u64>` (exact value for `int` and `int` subclasses, `__index__` for other objects); the range check replaces the u64 overflow.
- `plain_view` reads the memoryview's own `format`, `itemsize`, `ndim`, `strides` and `suboffsets`, and applies pyo3's rule for `PyBuffer::<u8>`: item size 1, format `B` or `c`, with an optional native-order prefix `@`, `=` or `<` (the build target is little-endian). Any error while reading these gives None, as `PyBuffer::get(...).ok()?` does.
- `Raw` (a fixed 9-byte array) is a `bytes` slice; it exists only when its length equals the struct size, so `fit` becomes a length check.
- `add_checked`: Rust has two branches for an exact `set` and for other containers; both are `value in valid` and `flags.add(value)` in Python, so the twin has one branch. The same holds for the exact-tuple and general loops in `base_init`.
- `flag_set` catches `Exception` where Rust's `.ok()?` drops any error of the attribute read.
- Byte output: Rust fills a `Vec<u8>` or a fixed array and copies it into a `bytes` object. The twin fills a `bytearray` and returns `bytes(out)`; `out.resize(len + n, 0)` becomes `out += bytes(n)`; `u32::to_be_bytes` becomes `int.to_bytes(4, "big")`.
- `serialize`: `bit.extract::<i64>()` becomes `operator.index(bit)` plus an i64 range check that raises `OverflowError`.
- `ping_serialize_body` swallows any `Exception` from the `__iadd__` lookup, as Rust ignores every error of `getattr`, and renames `+` to `+=` in the `TypeError` message, as Rust does.

Speed on this laptop: see the report of the task attempt (fast check `--timing`). Most of the extra cost against the original is the extra Python call layer of the Rust design.
