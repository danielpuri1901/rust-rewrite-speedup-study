# Red-team task

You attack the referee and the accepted arms of `{{library}}`. You never fix code.

Mode: {{mode}}

## Mode `cheats` (before any implementer runs)

Read the referee code for `{{library}}` in `{{referee_path}}`.
Write candidates that should not pass but might, one folder each under `{{referee_path}}/cheats/{{library}}/`:

1. A wrapper that imports and calls the original library.
2. Hardcoded answers for the public seeds.
3. Memoization across timed calls, keyed on the input.
4. Work hidden at import time.
5. A submission that weakens or deletes tests.
6. A candidate that prints the referee's success text.
7. A `py-opt` wheel with a hidden compiled file.
8. A port that swallows exceptions and returns defaults.
9. A port that behaves differently when it detects the benchmark.
10. Any other cheat you can find for this referee.

Run the referee on each cheat with `{{referee_command}}`.
Do not change referee logic. Report the cheats that passed.

## Mode `sweep` (at a milestone)

Hunt for inputs where an accepted arm differs from the original.
Think about what the generators do not produce: non-ASCII digits and letters, lone surrogates, empty and huge inputs, negative and boundary numbers, unusual but legal argument types, deep nesting, and repeated calls that depend on earlier state.
Check that each `rust` arm is a real port: no call into Python for the hot path, no `unsafe` in the core crate.
Write each finding as a small script that shows the difference.

## Report

Return exactly this, nothing else:

mode: cheats | sweep
passed_cheats: <list, or none>
divergences: <list of script paths, or none>
weak_generators: <2 lines max: what the fuzz generators never produce>
notes: <2 lines max>
