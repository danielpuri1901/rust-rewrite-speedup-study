# py-twin of sortedcontainers 2.4.0

The Python layer of the Rust arm (`__init__.py`, `sortedlist.py`, `sortedset.py`, `sorteddict.py`) is copied byte for byte.
`sortedcontainers/_core.py` takes the place of the Rust extension `_core` and offers the same module functions.

## Rust item to Python mirror (`_core.py`)

- `ga`, `gl`, `gi` (attribute getters): plain attribute access `slf._name`.
- `sub(l, i)`: plain indexing `l[i]`.
- `nth(l, i)`: `nth(l, i)`.
- `lt(a, b)` with exact int (i64) and exact float fast paths: `lt(a, b)`.
- `eq(a, b)` with exact int (i64) fast path: `eq(a, b)`.
- `probe_int(x)`: `probe_int(x)` (returns `None` for Rust `None`).
- `cmp_probe(item, x, px, right)`: `cmp_probe(item, x, px, right)`.
- `bis_left`, `bis_right` (hand-written bisection): `bis_left`, `bis_right`.
- `clear_list`: `clear_list`.
- `add_int`: `add_int`.
- `to_idx` (clamps huge ints to `i64::MIN / 4`, `i64::MAX / 4`): `to_idx`.
- `truthy`: `truthy`.
- `is_keyed` and `CLASSES` (`GILOnceCell`): `is_keyed` and module global `_CLASSES`.
- `order_list`: `order_list`.
- `set_len`: `set_len`.
- `expand`, `expand_with`: `expand`, `expand_with`.
- `delete`: `delete`.
- `build_index` (inner closure `pairs`): `build_index` and `_pairs`.
- `loc`: `loc`.
- `pos_of`: `pos_of`.
- `concat_all`: `concat_all`.
- `get_int`: `get_int`.
- `eq_zero_or_last`: `eq_zero_or_last`.
- `pos_obj`: `pos_obj`.
- `getpop_obj`: `getpop_obj`.
- `type_err`: `type_err`.
- `slice_indices`: `slice_indices`.
- `get_i`: `get_i`.
- `get_range`: `get_range`.
- `get_slice`, `get_slice_i`: `get_slice`, `get_slice_i`.
- `get_i_checked`: `get_i_checked`.
- `sorted_values`: `sorted_values`.
- `sort_list`: `sort_list`.
- `sort_exact_ints` (stable native sort of exact i64 ints, n >= 32): `sort_exact_ints`.
- `add_value`: `add_value`.
- `update_values`: `update_values`.
- `key_find`: `key_find`.
- `plain_find`: `plain_find`.
- `not_in`: `not_in`.
- `islice_lists`: `islice_lists`.
- `empty_iter`: `empty_iter`.
- `irange_impl`: `irange_impl`.
- `bisect_impl`: `bisect_impl`.
- `norm_bounds`: `norm_bounds` (with helper `_extract_i64` for `extract::<i64>()`).
- `pint`: not needed, Python int literals.
- pyfunctions `set_list_classes`, `add`, `update`, `_update`, `_expand`, `_delete`, `_build_index`, `_loc`, `_pos`, `__contains__`, `discard`, `remove`, `sd_setitem`, `sd_pop`, `__delitem__`, `__getitem__`, `_getitem`, `__setitem__`, `reverse`, `append`, `extend`, `insert`, `islice`, `_islice`, `irange`, `bisect_left`, `bisect_right`, `bisect`, `_bisect_right`, `count`, `copy`, `__copy__`, `pop`, `index`, `irange_key`, `_irange_key`, `bisect_key_left`, `_bisect_key_left`, `bisect_key_right`, `_bisect_key_right`, `bisect_key`: module functions of the same name.

## Where the twin differs and why

- Rust `extract::<i64>()` success is mirrored by an explicit range check `_fits_i64`. Python has no fixed-width int, so the i64 fast paths become "exact type and in i64 range" checks followed by the same Python comparison.
- `#[inline]` on `lt`, `eq`, `cmp_probe` cannot be expressed; they stay ordinary function calls.
- `downcast_into::<PyList>()` checks on attributes are dropped; Python indexing and attribute access are used directly.
- `Option<usize>` / `Option<i64>` returns use `None` as the sentinel.
- pyo3 argument conversion of `usize` / `i64` parameters (`_delete`, `_loc`, `_pos`, `_expand`, `_islice`) is not reproduced; the Python layer only passes ints there.
- `sort_exact_ints` uses `list.sort(key=keys.__getitem__)` on an index list for Rust's stable `sort_by_key`; both are stable, so the result is the same.
- `sd_setitem` and `sd_pop` use `dict.__contains__`, `dict.get`, `dict.__setitem__` and `dict.__delitem__` for the C-level `PyDict_*` calls, which also bypass subclass overrides.
- `build_index` computes `log(n - 1) / log(2)` with `math.log` for Rust `ln() / 2f64.ln()`.
