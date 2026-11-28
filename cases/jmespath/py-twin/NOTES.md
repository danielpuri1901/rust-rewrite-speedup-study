# jmespath py-twin: map from the Rust port to the Python twin

The Python layer of the Rust arm (`__init__.py`, `ast.py`, `compat.py`, `exceptions.py`, `functions.py`, `lexer.py`, `parser.py`, `visitor.py`) is copied unchanged.
`jmespath/_core.py` takes the place of the compiled extension and offers the same functions and classes.

## Rust item -> Python twin

- `struct G`, `static GLOBALS`, `g()` -> class `G` (slots) and module global `_GLOBALS`
- `init` -> `init(d)` (sets `_GLOBALS` once, like `GILOnceCell::set`)
- `err_from` -> not needed; Python raises the exception object directly
- `enum T`, `T::name` -> token kinds are their name strings
- `T::bp` -> dict `BP`
- `tname` -> the name string itself
- `tfixed` -> `tfixed(t)` over dict `FIXED`
- `struct Tok` -> class `Tok` (slots `t`, `value`, `start`, `end`)
- `struct Lx` -> class `Lx`
- `SUR_BASE`, `py_str` -> not needed (see differences)
- `simple_token` -> `simple_token(c)` over dict `SIMPLE`
- `is_start_ident`, `is_ident` -> `is_start_ident(c)`, `is_ident(c)`; `char::is_ascii_digit` -> `is_digit(c)`
- `Lx::next`, `rest`, `lexer_error`, `consume_until`, `consume_number`, `number_value`, `match_or_else`, `consume_literal`, `consume_quoted_identifier`, `consume_raw_string_literal`, `scan` -> methods of `Lx` with the same names
- `Lx::s` -> not needed (Python strings are used directly)
- `empty_error` -> `empty_error()`
- `expr_chars` -> `expr_chars(expression)`
- `lex` -> `lex(expression)`
- `tok_dict` -> `tok_dict(t)`
- `tokenize` (pyfunction) -> `tokenize(expression)`
- `enum K` -> constants `K_FIELD`, `K_SUB`, `K_INDEX_EXPR`, `K_SLICE`, `K_OTHER`
- `struct PN` -> class `PN` (slots `d`, `k`)
- `struct Ps` -> class `Ps`
- `LIMIT`, `CALLER_DEPTH`, `recursion_error` -> same names
- `Ps::node`, `n`, `identity`, `cur`, `la`, `advance`, `mk_err`, `parse_error_tok`, `incomplete_tok`, `maybe_eof`, `do_match` -> methods of `Ps` with the same names
- `Ps::expression`, `expression_inner`, `nud`, `nud_body`, `led`, `led_body` -> `Ps.expression` (one function, see differences)
- `Ps::framed` -> inline `self.fr += n` / check / `self.fr -= n` in each counted method
- `Ps::led_filter` -> inlined at its two call sites in `Ps.expression` (see differences)
- `Ps::index_expression` + `index_expression_body` -> `Ps.index_expression`
- `Ps::slice_expression` -> `Ps.slice_expression`
- `Ps::project_if_slice` + body -> `Ps.project_if_slice`
- `Ps::multi_select_list` + body -> `Ps.multi_select_list`
- `Ps::multi_select_hash` + body -> `Ps.multi_select_hash`
- `Ps::projection_rhs` + body -> `Ps.projection_rhs`
- `Ps::dot_rhs` + body -> `Ps.dot_rhs`
- `parse_dicts`, `do_parse`, `parse` (pyfunction) -> same names
- `enum Op` -> constants `OP_EQ` .. `OP_GTE` and dict `OPS`
- `enum Node`, `struct N` -> class `N` (slots `k`, `x`, `y`, `z`, `src`) with kind constants `FIELD` .. `UNKNOWN`
- `item` -> plain `d[k]`
- `convert`, `convert_kind` -> `convert(d)` (one function)
- `struct Compiled` (pyclass) -> class `Compiled` with `search(value, options=None)`
- `struct Ctx` -> class `Ctx`
- `enum Arg` -> `Arg::Py(o)` is the value itself, `Arg::Ex(n)` is the `N` instance (tested with `type(a) is N`)
- `is_dict_type` -> `is_dict_type(o)`
- `Ctx::plain`, `from_options`, `from_interp`, `interpreter`, `to_py`, `none` -> `Ctx.plain`, `Ctx.from_options`, `Ctx.from_interp`, `Ctx.interpreter`, `Ctx.to_py`, `None`
- `Ctx::ev`, `eval_inner` -> `Ctx.ev` (one function, see differences)
- `Ctx::need`, `ev_extra`, `actual_number`, `comparable`, `zero_or_one`, `equals`, `is_false`, `is_true`, `eval_expref`, `call_checked` -> methods of `Ctx` with the same names
- `struct SpecRef` -> tuple `(types, obj, variadic)`
- `type Sig`, `builtin_sig` -> dict `SIGS`, `builtin_sig(name)`
- `reverse_types` -> `reverse_types(t)` over dict `REVERSE_TYPES`
- `to_jmespath_type` -> `to_jmespath_type(t)` over dict `JMESPATH_TYPES`
- `pytype_name`, `arg_type_name`, `rust_order` -> same names
- `Ctx::types_obj`, `type_error`, `validate`, `type_check_single` -> methods of `Ctx` with the same names
- `validate` (pyfunction) -> `validate(args, signature, function_name)`
- `Ctx::key_type_error`, `by_key`, `call_builtin` -> methods of `Ctx` with the same names
- `call_builtin`, `visit`, `visit_one` (pyfunctions) -> same names
- `#[pymodule] _core` -> the module `jmespath/_core.py`

## Where the twin differs and why

- Python counts its own frames against the same recursion limit that the Rust port models. If the twin used one Python frame for each modeled frame, the real limit could fire before the modeled one, at other inputs than the Rust port. So the twin folds `expression_inner`, `nud` and `led` into `Ps.expression`, inlines `led_filter` at its two call sites, folds `eval_inner` into `Ctx.ev` and `convert_kind` into `convert`. The frame counter still moves exactly as in the Rust port, so `RecursionError` comes from the same modeled check for the same inputs.
- `visit_one` calls `eval_inner` directly in Rust. Because `eval_inner` is folded into `ev`, the twin sets `Ctx.top` so that the first `ev` call in slow mode runs the node body and later calls go through the subclass's `visit()`.
- Rust strings cannot hold lone surrogates, so the Rust port maps them to private-use characters (`SUR_BASE`, `py_str`, `expr_chars`). Python strings hold them, so the twin indexes the expression string directly.
- Rust needs a `Vec<char>` and `String` buffers; the twin indexes the Python string and builds buffers as lists of characters joined at the end.
- `number_value` parses `i64` in Rust and falls back to `int()`; the twin calls `int()` (the same result).
- Rust `match` on token kinds, node kinds and function names becomes `if`/`elif` chains in the same order, or a dict lookup for tables (`BP`, `FIXED`, `SIMPLE`, `SIGS`, `REVERSE_TYPES`, `JMESPATH_TYPES`).
- Rust `Option` values that can hold Python `None` use the sentinel `_NOVAL`.
- Rust restores the frame counter after every call, even on error; the twin uses `try`/`finally` in `ev` and `ev_extra` and plain decrements in the parser (a parse error ends the parse, so the counter is never read again).
- `#[pyclass(frozen)]` has no Python equivalent; `Compiled` uses `__slots__`.
- PyO3 type errors (a non-string expression, a non-string type name in a signature) are raised as `TypeError` with the PyO3 message.
