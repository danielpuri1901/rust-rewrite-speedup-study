# sortedcontainers red-team findings

Run a script with the interpreter paths as arguments: `python3 <script> ORIG_PYTHON ARM_PYTHON [ARM_PYTHON ...]`. It exits 1 when any arm differs.

- finding-1-rust-slice-step-near-isize-max.py: arm rust; input `SortedList(range(50))[3:40:2**63]`, `[31::sys.maxsize-1]`, same on SortedKeyList, SortedSet, SortedDict.keys(), and `del sl[8::sys.maxsize-1]`; expected [3] (one element; del removes one); got IndexError; declared types yes (slice of ints).
