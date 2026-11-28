# hyperframe py-opt notes

Pure Python, standard library only, same public surface as hyperframe 6.1.0.

## What changed

- Each concrete frame class has a flat `__init__`.
  It does the work of the `super()` chain (Frame, Padding, Priority) in one frame, in the same order: flags are added and checked before the stream ID check.
  Extra options are keyword-only, so the positional arity matches the original.
- The set of valid flag names, a name-to-bit map and a 256-entry flag-byte table are computed once per class at import (`_cache_flags`).
  Each cached value is used only while `cls.defined_flags` is still the list it came from; otherwise the code takes the original path.
- `parse_frame_header` builds a known class with `cls(stream_id)` and fills the flags from the table, which equals `parse_flags`.
  A class put into `FRAMES` by the user goes through the original generic path.
- Hot methods read the raw set inside `Flags` when `self.flags` is a `Flags`, and fall back to `in` for any other container.
- Each concrete class has its own textual copy of `Frame.serialize`.
  The code is the same; a separate code object per class keeps the attribute caches of the interpreter monomorphic (about 7% on serialize).
- `SettingsFrame.parse_body` uses `struct.iter_unpack` for the whole 6-byte entries and keeps the original error on a trailing partial entry.
  It does this only for `bytes`, `bytearray` and a `memoryview` with `strides == (1,)`.
  Every other buffer (strided, reversed, wider items, an empty or one-item view with another stride) runs the original per-entry loop, because `iter_unpack` needs a stride-1 buffer and counts bytes, not items.
- `DataFrame.serialize_body` returns `self.data` itself when there is no padding and the data is `bytes`.

## Known differences

- A `TypeError` for an unexpected keyword argument names the concrete class (`DataFrame.__init__()`) instead of `Frame.__init__()`.
  The exception class is the same.
