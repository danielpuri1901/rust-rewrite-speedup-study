# Library selection

Written 2026-11-28 by the orchestrator, before any arm ran.
The rule is in the design, section "Library selection rule".
This file records how the rule was read, the result, and every candidate with its verdict.

## Result

| role | library | rank | class | lines | version | pinned upstream commit | upstream tests on CPython 3.13 |
|---|---|---|---|---|---|---|---|
| pilot | `mdurl` | 60 | encoding or checksum | 552 | 0.1.2 | `executablebooks/mdurl@596bf1c8752de45fa576a52c315d6d8cc5bb1a4e` | 188 passed, under 1 s |
| main 1 | `h11` | 28 | text parsing | 2,619 | 0.16.0 | `python-hyper/h11@1c5b07581f058886c8bdd87adababd7d959dc7ca` | 78 passed, under 1 s |
| main 2 | `docstring-parser` | 129 | regular-expression extraction | 2,159 | 0.18.0 | `rr-/docstring_parser@87dca55a7b5bdc854ad1d190f1c461015ba5f008` | 254 passed, under 1 s |
| main 3 | `sortedcontainers` | 136 | data structures | 4,265 | 2.4.0 | `grantjenks/python-sortedcontainers@a1f52d6713dd2c2713a881d4f4d86ed68ff71cab` | 300 passed, 3 s |
| main 4 | `hyperframe` | 182 | formatting or serialization | 1,051 | 6.1.0 | `python-hyper/hyperframe@ab477bace67e22fe865c7d8379e4c4163c191e31` | 108 passed, 1 skipped, under 1 s |
| main 5 | `jmespath` | 50 | text parsing (second) | 1,729 | 1.1.0 | `jmespath/jmespath.py@6ff419a8b171d055a9bfc6904605bceb8b7a80ef` | 991 passed, 1 skipped, under 1 s |

The main libraries run in this order.
Qualifying libraries that were not taken: `isodate` (second in its class, rank 161), `tabulate` (second in its class, rank 183), `cycler` (second in its class, rank 197).
No library in the walked range falls in the classes "numeric or dynamic programming" or, after the pilot is removed, "encoding or checksum".

## How the rule was read

These readings were fixed by the orchestrator and are listed in `docs/DECISIONS.md` for Daniel's review.

1. Ranking: `hugovk/top-pypi-packages`, snapshot of 2026-11-01, 15,000 rows. Metadata: the PyPI JSON interface on 2026-11-28, latest release of each package.
2. Walk depth: ranks 1 to 200. Rule 3 needs a reading of each library, so the walk cannot cover 15,000 packages. The depth was set at 200 and every row has a verdict.
3. Rule 1 and rule 7 by machine: every wheel of the latest release must be `none-any`. A dependency that ships compiled wheels and sits in the hot path also fails rule 1.
4. Rule 2: "lines" are physical lines of all `.py` files in the sdist outside tests, documentation, examples, benchmarks and build scripts. The whole library is the ported surface, with no subsetting.
5. Rule 3: the core public interface takes plain data and returns plain data or the library's own value objects. A library fails when its default code path reads the clock, the file system, the environment or the network, uses unseeded randomness, or when its main interface is a wrapper or dispatcher around user callables.
6. Rule 4 was verified only for the pilot and the five main libraries, by running the upstream tests at the pinned commit on CPython 3.13.
7. Rule 5: the license field on PyPI. ISC and MPL are not on the list, so they fail.
8. Classes: "text parsing" is a hand-written lexer, parser or state machine over text or bytes. "Regular-expression extraction" means `re` patterns carry the hot path. "Formatting or serialization" means structured values become text or bytes as the main direction, or a binary wire format in both directions. "Encoding or checksum" is a character-level or byte-level transform. A library with "parser" in its summary that is not regex-driven is text parsing.
9. Pilot: the smallest qualifying library in the walked range. It is removed before the main libraries are taken.
10. Main libraries: the first qualifying library of each class in rank order, then second libraries in rank order until there are five.

Verdict codes: `R1` to `R7` name the rule that fails first or most clearly. `R1/R7` means the package ships compiled wheels. `QUALIFIES` means all seven rules hold (rule 4 checked only where noted above).

## Third-party Rust ports

The design says existing Rust ports are recorded but do not exclude a library.
The orchestrator did not search for ports, so that no port's design can leak into a brief.
Known without a search: none recorded.
The M1 research gate checks novelty at the level of the study, not per library.

## Candidate table, ranks 1 to 200

| rank | package | version | wheel | license | verdict | lines | reason |
|---|---|---|---|---|---|---|---|
| 1 | boto3 | 1.44.13 | pure | Apache-2.0 | R3 |  | network client |
| 2 | packaging | 26.4 | pure | Apache-2.0 OR BSD-2-Clause | R2 | 13658 | over 6,000 lines |
| 3 | typing-extensions | 4.16.0 | pure | PSF-2.0 | R3 |  | typing backports, no data workload |
| 4 | certifi | 2026.11.20 | pure | MPL-2.0 | R5 |  | MPL-2.0, and a data file only |
| 5 | idna | 3.20 | pure | BSD-3-Clause | R2 | 20422 | over 6,000 lines (tables) |
| 6 | urllib3 | 2.8.0 | pure | MIT | R3 |  | network |
| 7 | charset-normalizer | 3.5.3 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 8 | requests | 2.34.2 | pure | Apache-2.0 | R3 |  | network |
| 9 | cryptography | 50.0.2 | compiled | Apache-2.0 OR BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 10 | cffi | 2.1.1 | compiled | MIT-0 | R1/R7 |  | ships compiled wheels |
| 11 | pluggy | 1.7.0 | pure | MIT | R3 | 2400 | hook dispatch around user callables |
| 12 | pyyaml | 6.0.4 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 13 | pycparser | 3.12 | pure | BSD-3-Clause | R2 | 6840 | over 6,000 lines |
| 14 | pygments | 2.21.0 | pure | BSD-2-Clause | R2 | 128391 | over 6,000 lines |
| 15 | python-dateutil | 4.0.0 | pure | BSD-3-Clause | R2 | 8568 | over 6,000 lines; parser defaults read the clock |
| 16 | six | 1.17.0 | pure | MIT | R3 | 1220 | compatibility shims, no data workload |
| 17 | setuptools | 84.2.1 | pure | MIT | R3 |  | build tool, file system |
| 18 | pydantic | 2.14.4 | pure | MIT | R1 |  | hot path is the compiled pydantic-core |
| 19 | pydantic-core | 2.50.5 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 20 | click | 8.5.1 | pure | BSD-3-Clause | R3 | 12706 | command line framework, terminal I/O; also over 6,000 lines |
| 21 | numpy | 2.5.5 | compiled | BSD-3-Clause AND 0BSD AND MIT AND Zlib A | R1/R7 |  | ships compiled wheels |
| 22 | botocore | 1.44.13 | pure | Apache-2.0 | R3 |  | network |
| 23 | anyio | 4.16.0 | pure | MIT | R3 |  | async I/O |
| 24 | annotated-types | 0.8.0 | pure | MIT | R2 | 416 | under 500 lines; type markers |
| 25 | pytest | 9.2.0 | pure | MIT | R3 |  | test runner |
| 26 | iniconfig | 2.3.1 | pure | MIT | R2 | 449 | under 500 lines |
| 27 | typing-inspection | 0.4.5 | pure | MIT | R3 |  | typing introspection |
| 28 | h11 | 0.16.0 | pure | MIT | QUALIFIES | 2619 | text parsing: HTTP/1.1 parser and state machine with no I/O |
| 29 | attrs | 26.1.0 | pure | MIT | R3 |  | class generation around user classes |
| 30 | markupsafe | 3.0.4 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 31 | httpx | 0.29.0 | pure | BSD-3-Clause | R3 |  | network |
| 32 | httpcore | 1.0.9 | pure | BSD-3-Clause | R3 |  | network |
| 33 | s3transfer | 0.19.3 | pure | Apache License 2.0 | R3 |  | network |
| 34 | protobuf | 7.36.2 | compiled | 3-Clause BSD License | R1/R7 |  | ships compiled wheels |
| 35 | python-dotenv | 1.2.4 | pure | BSD-3-Clause | R3 | 1118 | reads files and the environment |
| 36 | pyjwt | 2.15.1 | pure | MIT | R3 |  | clock checks, hot path in hashlib or cryptography |
| 37 | jinja2 | 3.1.6 | pure | BSD License | R1 |  | depends on compiled markupsafe; compiles templates to Python code |
| 38 | pandas | 3.1.1 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 39 | aiobotocore | 3.10.0 | pure | Apache-2.0 | R3 |  | network |
| 40 | starlette | 1.10.0 | pure | BSD-3-Clause | R3 |  | web framework |
| 41 | opentelemetry-api | 1.45.2 | pure | Apache-2.0 | R3 |  | tracing interface, clock |
| 42 | platformdirs | 4.14.9 | pure | MIT | R3 |  | environment and file system |
| 43 | pillow | 13.0.0 | compiled | MIT-CMU | R1/R7 |  | ships compiled wheels |
| 44 | uvicorn | 0.54.0 | pure | BSD-3-Clause | R3 |  | network server |
| 45 | pathspec | 1.1.1 | pure | Mozilla Public License 2.0 (MPL 2.0) | R5 |  | MPL-2.0 |
| 46 | rpds-py | 2026.9.1 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 47 | fsspec | 2026.9.0 | pure | BSD-3-Clause | R3 |  | file systems |
| 48 | jsonschema | 4.26.0 | pure | MIT | R1 |  | depends on compiled rpds-py through referencing |
| 49 | filelock | 4.3.2 | pure | MIT | R3 |  | file system |
| 50 | jmespath | 1.1.0 | pure | MIT | QUALIFIES | 1729 | text parsing: lexer, parser and interpreter for JSON queries |
| 51 | tzdata | 2026.6 | pure | Apache-2.0 | R3 |  | data files only |
| 52 | referencing | 0.37.0 | pure | MIT | R1 |  | depends on compiled rpds-py |
| 53 | tomlkit | 0.15.3 | pure | MIT | R2 | 6582 | over 6,000 lines |
| 54 | jsonschema-specifications | 2025.9.1 | pure | MIT | R3 |  | data files only |
| 55 | multidict | 7.2.1 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 56 | markdown-it-py | 4.3.0 | pure | MIT License | R2 | 7589 | over 6,000 lines |
| 57 | rich | 15.0.0 | pure | MIT | R3 |  | terminal rendering |
| 58 | aiohttp | 3.14.5 | compiled | Apache-2.0 AND MIT | R1/R7 |  | ships compiled wheels |
| 59 | yarl | 1.25.1 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 60 | mdurl | 0.1.2 | pure | MIT License | QUALIFIES | 552 | encoding: URL percent-encoding, decoding and parsing |
| 61 | propcache | 0.5.4 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 62 | pip | 26.3 | pure | MIT | R3 |  | installer |
| 63 | annotated-doc | 0.0.7 | pure | MIT | R3 |  | a marker class, no workload |
| 64 | websockets | 17.4 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 65 | fastapi | 0.165.0 | pure | MIT | R3 |  | web framework |
| 66 | googleapis-common-protos | 1.76.0 | pure | Apache-2.0 | R1 |  | depends on compiled protobuf |
| 67 | pytz | 2026.6 | pure | MIT | R3 |  | time zone data lookup from data files |
| 68 | frozenlist | 1.8.0 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 69 | tqdm | 4.70.1 | pure | MPL-2.0 AND MIT | R3 |  | terminal and clock |
| 70 | pyasn1 | 0.6.5 | pure | BSD-2-Clause | R2 | 11586 | over 6,000 lines |
| 71 | aiosignal | 1.4.0 | pure | Apache 2.0 | R1 |  | depends on compiled frozenlist |
| 72 | aiohappyeyeballs | 2.7.1 | pure | PSF-2.0 | R3 |  | network |
| 73 | sniffio | 1.3.1 | pure | MIT OR Apache-2.0 | R3 |  | runtime detection |
| 74 | pydantic-settings | 2.16.3 | pure | MIT | R3 |  | reads environment and files |
| 75 | wrapt | 2.5.2 | compiled | BSD-2-Clause | R1/R7 |  | ships compiled wheels |
| 76 | python-multipart | 0.0.34 | pure | Apache-2.0 | R3 | 2343 | callback-driven interface (on_field, on_file) and temporary files |
| 77 | google-auth | 2.63.1 | pure | Apache 2.0 | R3 |  | network and cryptography |
| 78 | pyarrow | 26.0.1 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 79 | trove-classifiers | 2026.9.21.13 | pure | Apache Software License | R3 |  | a data list |
| 80 | zipp | 4.1.2 | pure | MIT | R3 |  | file system |
| 81 | lxml | 6.2.0 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 82 | tenacity | 9.2.1 | pure | Apache-2.0 | R3 |  | clock and user callables |
| 83 | importlib-metadata | 10.2.0 | pure | Apache-2.0 | R3 |  | file system |
| 84 | pyasn1-modules | 0.4.2 | pure | BSD | R3 |  | ASN.1 schema definitions on pyasn1, no workload of its own |
| 85 | ruff | 0.17.6 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 86 | sqlalchemy | 2.1.9 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 87 | jiter | 0.19.0 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 88 | greenlet | 3.5.6 | compiled | MIT AND PSF-2.0 | R1/R7 |  | ships compiled wheels |
| 89 | hatchling | 1.33.0 | pure | MIT | R3 |  | build tool |
| 90 | wheel | 0.48.0 | pure | MIT | R3 |  | archive files |
| 91 | pyparsing | 3.3.3 | pure | MIT | R2 | 13310 | over 6,000 lines |
| 92 | grpcio | 1.85.4 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 93 | regex | 2026.11.25 | compiled | Apache-2.0 AND CNRI-Python | R1/R7 |  | ships compiled wheels |
| 94 | truststore | 0.10.5 | pure | MIT | R3 |  | operating system trust store |
| 95 | scipy | 1.18.1 | compiled | BSD License | R1/R7 |  | ships compiled wheels |
| 96 | grpcio-status | 1.85.4 | pure | Apache-2.0 | R1 |  | depends on compiled grpcio |
| 97 | openai | 3.60.0 | pure | Apache-2.0 | R3 |  | network |
| 98 | httpx2 | 2.16.2 | pure | BSD-3-Clause | R3 |  | network |
| 99 | watchfiles | 1.3.0 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 100 | httpcore2 | 2.16.2 | pure | BSD-3-Clause | R3 |  | network |
| 101 | psutil | 7.2.2 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 102 | google-api-core | 2.44.0 | pure | Apache 2.0 | R3 |  | network |
| 103 | openpyxl | 3.1.5 | pure | MIT | R3 |  | file I/O |
| 104 | et-xmlfile | 2.0.0 | pure | MIT | R3 |  | incremental file writer |
| 105 | soupsieve | 4.1.3 | pure | MIT | R3 | 5525 | works on BeautifulSoup trees, not on plain data |
| 106 | distro | 1.9.0 | pure | Apache License, Version 2.0 | R3 |  | reads operating system files |
| 107 | opentelemetry-semantic-conventions | 0.66b2 | pure | Apache-2.0 | R3 |  | constants |
| 108 | coverage | 7.17.5 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 109 | opentelemetry-sdk | 1.45.2 | pure | Apache-2.0 | R3 |  | clock and exporters |
| 110 | beautifulsoup4 | 4.15.0 | pure | MIT License | R2 | 11450 | over 6,000 lines |
| 111 | shellingham | 1.5.4 | pure | ISC License | R5 |  | ISC license; process inspection |
| 112 | sse-starlette | 3.7.1 | pure | BSD-3-Clause | R3 |  | network |
| 113 | s3fs | 2026.9.0 | pure | BSD | R3 |  | network |
| 114 | mypy-extensions | 1.2.0 | pure | MIT | R3 |  | typing markers |
| 115 | typer | 0.29.3 | pure | MIT | R3 |  | command line framework |
| 116 | mcp | 2.3.0 | pure | MIT | R3 |  | network |
| 117 | proto-plus | 1.29.0 | pure | Apache 2.0 | R1 |  | depends on compiled protobuf |
| 118 | colorama | 0.4.6 | pure | BSD License | R3 |  | terminal |
| 119 | wcwidth | 0.9.5 | compiled | MIT License | R1/R7 |  | ships compiled wheels |
| 120 | uvloop | 0.23.0 | compiled | MIT License | R1/R7 |  | ships compiled wheels |
| 121 | huggingface-hub | 2.5.0 | pure | Apache-2.0 | R3 |  | network |
| 122 | dnspython | 2.9.2 | pure | ISC | R5 |  | ISC license; network |
| 123 | requests-oauthlib | 2.0.0 | pure | ISC | R3 |  | network |
| 124 | httptools | 0.9.0 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 125 | tomli | 2.5.0 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 126 | pytest-asyncio | 1.5.0 | pure | Apache-2.0 | R3 |  | test plugin |
| 127 | cachetools | 8.0.3 | pure | MIT | R3 | 1711 | TTLCache and TLRUCache read the clock by default; the decorators wrap user callables |
| 128 | opentelemetry-proto | 1.45.2 | pure | Apache-2.0 | R1 |  | depends on compiled protobuf |
| 129 | docstring-parser | 0.18.0 | pure | MIT | QUALIFIES | 2159 | regular-expression extraction: 32 `re` calls pull fields out of docstrings |
| 130 | editables | 0.6 | pure | MIT License | R3 |  | import hooks and file system |
| 131 | oauthlib | 4.0.1 | pure | BSD-3-Clause | R2 | 12645 | over 6,000 lines |
| 132 | werkzeug | 3.1.9 | pure | BSD-3-Clause | R3 |  | web toolkit; depends on compiled markupsafe |
| 133 | more-itertools | 11.2.1 | pure | MIT | R2 | 7267 | over 6,000 lines |
| 134 | virtualenv | 21.15.14 | pure | MIT | R3 |  | file system |
| 135 | defusedxml | 0.7.1 | pure | PSFL | R3 |  | wrappers around the standard library XML parsers |
| 136 | sortedcontainers | 2.4.0 | pure | Apache 2.0 | QUALIFIES | 4265 | data structures: sorted list, dict and set |
| 137 | opentelemetry-exporter-otlp-proto-common | 1.45.2 | pure | Apache-2.0 | R1 |  | depends on compiled protobuf |
| 138 | networkx | 3.7 | pure | BSD-3-Clause | R2 | 120692 | over 6,000 lines |
| 139 | pytest-cov | 7.1.0 | pure | MIT | R3 |  | test plugin |
| 140 | redis | 8.2.0 | pure | MIT | R3 |  | network |
| 141 | distlib | 0.4.4 | pure | PSF-2.0 | R3 |  | packaging tools, file system |
| 142 | exceptiongroup | 1.3.2 | pure | MIT License | R3 |  | backport of a builtin, traceback machinery |
| 143 | hf-xet | 1.8.0 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 144 | fonttools | 4.69.1 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 145 | msgpack | 1.2.4 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 146 | psycopg2-binary | 2.9.13 | compiled | LGPL with exceptions | R1/R7 |  | ships compiled wheels |
| 147 | itsdangerous | 2.2.0 | pure | BSD License | R3 |  | timestamps from the clock, hot path in hashlib |
| 148 | opentelemetry-exporter-otlp-proto-http | 1.45.2 | pure | Apache-2.0 | R3 |  | network |
| 149 | mako | 1.4.3 | pure | MIT | R1 |  | depends on compiled markupsafe; compiles templates to Python code |
| 150 | alembic | 1.20.1 | pure | MIT | R3 |  | database migrations |
| 151 | requests-toolbelt | 1.0.0 | pure | Apache 2.0 | R3 |  | network |
| 152 | orjson | 3.13.0 | compiled | MPL-2.0 AND (Apache-2.0 OR MIT) | R1/R7 |  | ships compiled wheels |
| 153 | prompt-toolkit | 3.0.53 | pure | BSD License | R3 |  | terminal |
| 154 | tiktoken | 0.14.0 | compiled | MIT License                  Copyright ( | R1/R7 |  | ships compiled wheels |
| 155 | scikit-learn | 1.9.1 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 156 | tokenizers | 0.23.3 | compiled | Apache Software License | R1/R7 |  | ships compiled wheels |
| 157 | rsa | 4.9.1 | pure | Apache-2.0 | R3 |  | unseeded randomness in key generation and padding |
| 158 | cloudpickle | 3.1.3 | pure | BSD-3-Clause | R3 |  | pickles code objects, interpreter-specific |
| 159 | threadpoolctl | 3.8.0 | pure | BSD-3-Clause | R3 |  | native library introspection |
| 160 | mypy | 2.4.1 | compiled | MIT | R1/R7 |  | ships compiled wheels |
| 161 | isodate | 0.7.2 | pure | BSD License | QUALIFIES | 1438 | regular-expression extraction: ISO 8601 parsing by `re` patterns |
| 162 | flask | 3.1.3 | pure | BSD-3-Clause | R3 |  | web framework |
| 163 | email-validator | 2.4.0 | pure | Unlicense | R3 |  | DNS lookups |
| 164 | anthropic | 2.14.0 | pure | Apache-2.0 | R3 |  | network |
| 165 | nodeenv | 1.12.0 | pure | BSD | R3 |  | installer |
| 166 | pyopenssl | 26.4.0 | pure | Apache License, Version 2.0 | R1 |  | depends on compiled cryptography |
| 167 | python-discovery | 1.9.8 | pure | MIT | R3 |  | file system |
| 168 | httpx-sse | 0.4.3 | pure | MIT | R3 |  | network |
| 169 | joblib | 1.6.0 | pure | BSD-3-Clause | R3 |  | process pools and disk cache |
| 170 | psycopg | 3.3.9 | pure | LGPL-3.0-only | R3 |  | database |
| 171 | blinker | 1.9.0 | pure | MIT License | R3 | 593 | signal dispatch to user callables |
| 172 | matplotlib | 3.11.2 | compiled | Python Software Foundation License | R1/R7 |  | ships compiled wheels |
| 173 | zstandard | 0.25.0 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 174 | tzlocal | 5.4.5 | pure | MIT | R3 |  | system time zone |
| 175 | execnet | 2.1.2 | pure | MIT | R3 |  | processes and network |
| 176 | pytest-xdist | 3.8.0 | pure | MIT | R3 |  | test plugin |
| 177 | h2 | 4.4.1 | pure | MIT | R2 | 6391 | over 6,000 lines |
| 178 | google-cloud-core | 2.8.0 | pure | Apache 2.0 | R3 |  | network |
| 179 | hpack | 4.2.0 | pure | MIT | R2 | 6129 | over 6,000 lines (Huffman table) |
| 180 | websocket-client | 1.9.2 | pure | Apache-2.0 | R3 |  | network |
| 181 | psycopg-binary | 3.3.9 | compiled | LGPL-3.0-only | R1/R7 |  | ships compiled wheels |
| 182 | hyperframe | 6.1.0 | pure | MIT License | QUALIFIES | 1051 | formatting or serialization: HTTP/2 frame serializer and parser |
| 183 | tabulate | 0.10.0 | pure | MIT | QUALIFIES | 3074 | formatting or serialization: tables as text |
| 184 | pynacl | 1.6.2 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 185 | azure-core | 1.41.0 | pure |  | R3 |  | network |
| 186 | kiwisolver | 1.5.1 | compiled | BSD License | R1/R7 |  | ships compiled wheels |
| 187 | pypdf | 7.2.0 | pure | BSD-3-Clause | R2 | 51874 | over 6,000 lines |
| 188 | ruamel-yaml | 0.19.1 | pure | MIT | R2 | 14794 | over 6,000 lines |
| 189 | bcrypt | 5.0.0 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 190 | opentelemetry-instrumentation | 0.66b2 | pure | Apache-2.0 | R3 |  | instrumentation hooks |
| 191 | google-cloud-storage | 3.17.2 | pure | Apache-2.0 | R3 |  | network |
| 192 | google-cloud-bigquery | 3.47.0 | pure | Apache 2.0 | R3 |  | network |
| 193 | chardet | 7.7.0 | compiled | 0BSD | R1/R7 |  | ships compiled wheels |
| 194 | msal | 1.39.0 | pure | MIT | R3 |  | network |
| 195 | google-crc32c | 1.9.0 | compiled | Apache-2.0 | R1/R7 |  | ships compiled wheels |
| 196 | contourpy | 1.4.0 | compiled | BSD-3-Clause | R1/R7 |  | ships compiled wheels |
| 197 | cycler | 0.12.1 | pure | BSD License | QUALIFIES | 573 | data structures: composable cycles of style dictionaries |
| 198 | langchain | 1.5.2 | pure | MIT | R3 |  | network |
| 199 | prometheus-client | 0.26.0 | pure | Apache-2.0 AND BSD-2-Clause | R3 | 5322 | clock and process metrics |
| 200 | dill | 0.4.1 | pure | BSD-3-Clause | R3 | 6366 | pickles interpreter objects; also over 6,000 lines |
