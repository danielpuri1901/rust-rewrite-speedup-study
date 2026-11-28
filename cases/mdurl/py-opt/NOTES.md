# mdurl py-opt notes

The arm keeps the original public surface, the original caches (`encode_cache`, `decode_cache`) and their behavior after an error.
Arguments that are not an exact `str` (or a `keep_escaped` that is not a `bool`) go through the original algorithm.

- `encode`: work on the UTF-8 bytes.
  Fix "%" first (one regex), then do one single-byte `bytes.replace` per distinct unsafe byte.
  Lone surrogates become U+FFFD first; a surrogate pair raises the same `UnicodeEncodeError` as the original.
  With more than 40 distinct unsafe bytes, one `str.translate` over the Latin-1 view is faster.
- `decode`: map "%" to "=" and decode all escapes at once with `binascii.a2b_qp`.
  Literal excluded characters and literal "=" get marker bytes that never occur in UTF-8.
  The result is used only when it is strict UTF-8 and no escape decoded to a marker byte.
  Then every run of escapes is valid UTF-8 on its own, and the original per-run algorithm gives the same text.
  In all other cases, and for excludes that contain "%" or hex digits, the original per-run algorithm runs.
  A text cut at its end can end in a broken run ("%E4%B8", "%6").
  Runs decode independently, so the last run goes through the original per-run function and the rest through the bulk decoder.
- `parse`: the same steps as the original on one string with a start index, with one regex search instead of one `find` per delimiter.
- Derived per-exclude tables live in a second dict keyed like the original cache and are built from the original cache list.
