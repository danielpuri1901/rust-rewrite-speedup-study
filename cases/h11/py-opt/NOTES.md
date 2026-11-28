# h11 py-opt arm

Pure Python, standard library only.
The package started as a copy of h11 0.16.0 and keeps its modules, names and behavior.
Every fast path below either gives the same result as the original code or hands the input to the original code, which then raises the same error.

## Changes

- Header blocks: one regex pass (`findall`) over the whole block instead of one `fullmatch` per line.
  A cheap pattern (`[^\r]*` for the value) is trusted only when the block has no NUL, VT or FF and the match count equals the line count.
  Otherwise a precise pattern with the same language as `header_field_re` runs, and after that the original line-by-line code.
- Parsed events are built with `object.__new__` and `object.__setattr__`, skipping the constructor checks that the parser has already done.
- `normalize_and_validate` for user headers: names and values are checked in bulk (joined with LF, `translate`, `strip`), not with two regexes per header.
- `Headers` keeps the lowercase names that the parser or the fast normalizer computed (`_names` slot), so `get_comma_header` finds a header with a C-level list scan.
- Body readers and the receive buffer: buffer operations inlined; one anchored match reads a chunk footer plus the next chunk header.
- `Connection`: the receive and send paths are inlined; `Data` in `SEND_BODY` skips the state machine, because that transition never changes any state.
- `send()` builds request and response heads with one `join`; `send_with_data_passthrough` still returns the original chunk list.

## Upstream concern (kept as is)

`ConnectionState._fire_event_triggered_transitions` formats its error with `event_type.__name__`.
For a server switch event the event type is a tuple, so for example a second `InformationalResponse(101)` after a protocol switch raises `AttributeError` instead of `LocalProtocolError`.
