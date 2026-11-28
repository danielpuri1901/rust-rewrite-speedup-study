# jmespath py-opt notes

Pure Python, standard library only. Same public behavior as jmespath 1.1.0.

## What changed

- `ParsedResult.search` with default options compiles the AST once into nested closures (`visitor.compile_ast`) and caches the closure on the `ParsedResult`.
  Custom `dict_cls`, custom functions, a changed `TreeInterpreter.MAP_TYPE`, and ASTs deeper than 60 levels use the original `TreeInterpreter`.
  Deep ASTs use the visitor so that `RecursionError` happens at the same depth as in the original (closures use fewer stack frames).
- The closures specialize common shapes: field chains, field reads in hashes and projections, field-versus-literal comparisons (also fused into filters), one-argument function calls, and `sort_by`/`min_by`/`max_by` with a literal `&expr`.
  Function argument checks are precomputed per signature; on any doubt they call the original `_validate_arguments`, which raises the original error.
- The lexer splits the expression with one regular expression (`_TOKEN.findall`) and applies the original per-token rules, including the `end` quirks.
  The parser takes tuple tokens from `Lexer._scan_into`; `Lexer.tokenize` still yields the original dicts lazily, with errors after the earlier tokens.
- The parser dispatches nud/led through dicts instead of `getattr` with a formatted name.
  The call structure of the parser methods is unchanged, so parser recursion depth matches the original.
- `Parser.parse` uses `dict.get` on the cache instead of catching `KeyError`.

## Known differences

- An `_Expression` has one extra attribute `_fn` (the compiled closure, or `None`).
- A `ParsedResult` gets an attribute `_compiled` after its first default-options search.
- `Lexer.tokenize` scans eagerly at the first `next()`: a legacy-literal warning for a later token is emitted at the first `next()`, not when that token is reached.
