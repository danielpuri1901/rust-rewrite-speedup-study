# hyperframe red-team findings

Run a script with the interpreter paths as arguments: `python3 <script> ORIG_PYTHON ARM_PYTHON [ARM_PYTHON ...]`. It exits 1 when any arm differs.

- finding-1-rust-pickle-deepcopy-frame.py: arm rust; input `pickle.dumps(DataFrame(1, b"abc"))`, `copy.deepcopy(frame)`, `pickle.dumps(frame.flags)`, `copy.copy(frame.flags)`; expected copy and round trip work; got TypeError "cannot pickle 'Flags' object"; declared types yes (no unusual arguments).
- finding-2-rust-py-twin-class-hierarchy.py: arms rust, py-twin; input `Frame.__mro__`, `Padding.__mro__`, `Priority.__mro__`, `Flags.__mro__`; expected (Frame, object), (Padding, object), (Flags, MutableSet, ...); got an extra FrameBase / FlagsBase base; declared types yes.
- finding-3-rust-py-twin-memoryview-format.py: arms rust, py-twin; input `parse_body(memoryview(raw).cast("I"))` for RstStream, Ping, GoAway, padded Data, and `parse_frame_header(memoryview(array("H", [1,2,3,4])))`; expected InvalidFrameError (length counted in items); got a parsed frame, and TypeError for the header; declared types yes (memoryview).
- finding-4-rust-py-twin-noncontiguous-memoryview.py: arms rust, py-twin; input `parse_frame_header(memoryview(...)[::2])` and GoAway `parse_body(memoryview(...)[::2])`; expected BufferError; got a parsed frame; declared types yes (memoryview).
- finding-5-py-opt-settings-empty-strided-memoryview.py: arm py-opt; input SettingsFrame `parse_body(memoryview(b"")[::2])`; expected settings={} (no error); got BufferError; declared types yes (memoryview).
