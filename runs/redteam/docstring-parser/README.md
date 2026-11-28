# docstring-parser red-team findings

Run a script with the interpreter paths as arguments: `python3 <script> ORIG_PYTHON ARM_PYTHON [ARM_PYTHON ...]`. It exits 1 when any arm differs.

- finding-1-rust-lone-surrogate.py: arm rust; input `parse("Short.\n\n:param x: " + chr(0xD800) + " y", REST)`; expected a Docstring with description '\ud800 y'; got UnicodeEncodeError; declared types yes (str).
- finding-2-rust-deprecation-dotted-capital-i.py: arm rust; input ReST `:deprecated: 1.İ0 reason` (also U+0131); expected version '1.İ0', description 'reason'; got version None, description '1.İ0 reason'; declared types yes.
- finding-3-rust-py-twin-google-title-is-regex.py: arms rust, py-twin; input `GoogleParser([Section("Note.", "note", SINGULAR)]).parse("Short.\n\nNoteX:\n    body text")` (also "Args?", "A|B", "Notes (x)"); expected long_description None (title matched as regex), and no section for "Notes (x)"; got long_description 'NoteX:\n    body text', and a meta for "Notes (x)"; declared types yes.
- finding-4-rust-py-twin-numpydoc-title-is-regex.py: arms rust, py-twin; input `NumpydocParser([Section("Notes (x)", "notes")])` and `Section("A.B", ...)` on "AxB\n---"; expected no section for "Notes (x)", KeyError for "A.B"; got a DocstringMeta for "Notes (x)" and plain text for "AxB"; declared types yes.
- finding-5-rust-py-twin-google-title-trailing-space.py: arms rust, py-twin; input `GoogleParser([Section("Args ", "param", MULTIPLE)], title_colon=False).parse("Short.\n\nArgs \n    x: y")`; expected one DocstringParam x; got no meta, text in long_description; declared types yes.
- finding-6-rust-py-twin-sections-dict-edit.py: arms rust, py-twin; input `p = GoogleParser(); p.sections["Custom"] = Section(...)` then parse "Custom:" text; expected not a section (titles_re is stale); got a DocstringMeta custom; declared types yes (documented .sections attribute, no add_section call).
