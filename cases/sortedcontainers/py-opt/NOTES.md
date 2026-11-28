# py-opt arm of sortedcontainers 2.4.0

This arm is the original package with a few hot paths rewritten.
The storage layout, the split and merge policy, the lazy positional index and `_check()` are unchanged.

## Changes

- `SortedList.add` runs the body of `_expand` inline.
- `SortedList.discard` and `SortedList.remove` run the body of `_delete` inline.
- `SortedList.__getitem__` runs the body of `_pos` inline.
- `SortedList.bisect_left` and `SortedList.bisect_right` run the body of `_loc` inline.
- `_loc`: when at most 64 sublists lie before or after `pos`, it sums the index leaves on that side in C (`sum` of a slice) instead of walking up the tree.
- `_pos` and the inline copy in `__getitem__`: with 9 to 128 sublists, it guesses the sublist from the mean sublist length, sums the leaves before the guess in C, then steps along the leaves. With fewer or more sublists it uses the tree descent.
- The tree descent and the tree ascent use fewer bytecode operations per level.
- `SortedList.update` skips the two generator expressions when the result has zero or one sublist.

For a consistent index (every state that the public API can reach), the leaf sums give the same numbers as the tree walk.

## Measured on this laptop (CPython 3.13, best of 5 runs, public sample)

| workload | S | M | L |
| --- | --- | --- | --- |
| sortedlist_mixed | 1.04-1.08x | 1.02-1.03x | 1.08x |
| sorteddict_mixed | 1.04x | 1.02x | 1.04-1.05x |
| sortedset_algebra | 1.13x | 1.02x | 1.02x |

The set workload spends most of its time in C (`set` operations and `sorted`), so there is little to gain there.

## Tried and dropped

- Inlining `SortedList.add` into `SortedDict.__setitem__`: no measurable gain.
- Module-level alias for `dict.__setitem__`: no measurable gain.
- Other loop shapes for the index update in `add` and `discard`: no measurable gain.

## Known difference

A subclass that overrides `_expand`, `_delete`, `_pos` or `_loc` no longer sees calls from the inlined paths.
