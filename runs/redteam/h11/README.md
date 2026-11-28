# h11 red-team findings

Run a script with the interpreter paths as arguments: `python3 <script> ORIG_PYTHON ARM_PYTHON`. It exits 1 when the difference is present.

- finding-1-py-opt-send-str-data-state.py: arm py-opt; input `Connection.send(Data(data="abc"))` in SEND_BODY on a chunked response; expected (original) TypeError and our_state stays SEND_BODY; got TypeError and our_state ERROR (their_state MUST_CLOSE); declared types no (Data.data is bytes).
