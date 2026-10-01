# TOML parser — development contract

## 1  Public API

```python
from tomlette import loads, load, TOMLDecodeError
```

| Symbol | Signature | Returns |
|--------|-----------|---------|
| `loads` | `loads(s: str) -> dict` | Parsed TOML as a Python `dict` |
| `load` | `load(fp) -> dict` | Same, from a binary file object |
| `TOMLDecodeError` | `TOMLDecodeError(msg, line, col)` | Exception |

`TOMLDecodeError` is a `ValueError` with attributes
`.msg` (str), `.line` (int, 1-based), `.col` (int, 1-based), and
`str(exc)` → `f"{msg} (line {line}, column {col})"`.

### Value types returned

| TOML type | Python type | Notes |
|-----------|------------|-------|
| string | `str` | |
| integer | `int` | |
| float | `float` | `inf`, `-inf`, `nan` supported |
| boolean | `bool` | |
| offset date-time | `datetime.datetime` (tz-aware) | `tzinfo` is not None |
| local date-time | `datetime.datetime` (naive) | `tzinfo` is None |
| local date | `datetime.date` | |
| local time | `datetime.time` | |
| array | `list` | |
| table | `dict` | |

Fractional seconds beyond microseconds are truncated.

---

## 2  Constraints

* Pure Python standard library — **no** `tomllib`, `tomli`, or any external TOML library.
* `requires-python >= 3.11` (f-string `=` debugging etc. available).

---

## 3  NOT-YET-IMPLEMENTED rule

**The parser must never silently accept something it does not fully
validate.**

When the parser encounters syntax it does **not** yet support, it must
raise **`NotImplementedError`** — **never** `TOMLDecodeError`.

This rule ensures that:

1. Invalid cases cannot pass by accident (an incomplete parser would
   raise `NotImplementedError` rather than return a possibly wrong
   dict).
2. Later regress are detectable: a case that was once `NotImplementedError`
   should not flip to returning a dict.

---

## 4  Error-position convention

Every `TOMLDecodeError` carries a real position `(line, col)` where:

* `line` and `col` are **1-based**.
* `col` counts **Unicode code points** (a tab is 1, an é is 1).
* Lines are broken by LF or CRLF.

### Rules

| Rule | Description | Points at |
|------|-------------|-----------|
| R1 | Malformed value token (number, date/time, bool, unknown bare word) | First character of the value |
| R2 | Error **inside** a string (bad escape, raw newline, control char) | The offending character |
| R3 | Unexpected or missing character | The unexpected char, the newline, or position past last char at EOF |
| R4 | Redefinition errors | First character of the offending key (start of dotted key; first key char in table header brackets) |

---

## 5  Area list and rules

Each test-case ID is classified into an area by **ordered regex rules**
(first match wins).

| # | Regex (matched against case ID) | Area |
|---|--------------------------------|------|
| 1 | `^(valid\|invalid)/spec-1\.0\.0/` | spec |
| 2 | `^valid/(example\|spec-example-1\|spec-example-1-compact\|multibyte)$` | spec |
| 3 | `^valid/comment/(everywhere\|tricky)$` | spec |
| 4 | `^invalid/(table\|key\|inline-table)/(duplicate\|overwrite\|redefine\|append-with-dotted-keys\|dotted-redefine\|super-twice)` | redefinition |
| 5 | `^invalid/array/(extend-defined-aot\|extending-table\|tables-)` | redefinition |
| 6 | `^(valid\|invalid)/table/array-` | array-tables |
| 7 | `^valid/key/(dotted-04\|like-date)$` | array-tables |
| 8 | `^valid/inline-table/key-dotted-04$` | array-tables |
| 9 | `^invalid/key/(after-array\|no-eol-04)$` | array-tables |
| 10 | `^invalid/table/rrbrace$` | array-tables |
| 11 | `^valid/array/(array-subtables\|open-parent-table\|table-array-string-backslash)` | array-tables |
| 12 | `^(valid\|invalid)/inline-table/` | inline-tables |
| 13 | `^valid/array/(mixed-string-table\|nested-inline-table)$` | inline-tables |
| 14 | `^invalid/array/no-close-(table-\|0[4-7]$)` | inline-tables |
| 15 | `^invalid/string/missing-quotes-inline-table$` | inline-tables |
| 16 | `^valid/key/start$` | inline-tables |
| 17 | `^invalid/string/(missing-quotes-array\|no-open-0[2468])$` | arrays |
| 18 | `^valid/comment/after-literal-no-ws$` | numbers |
| 19 | `^(valid\|invalid)/(table\|key)/` | tables |
| 20 | `^valid/implicit-` | tables |
| 21 | `^(valid\|invalid)/array/` | arrays |
| 22 | `^(valid\|invalid)/(datetime\|local-date\|local-datetime\|local-time)/` | datetimes |
| 23 | `^(valid\|invalid)/(integer\|float)/` | numbers |
| 24 | `^(valid\|invalid)/string/` | strings |
| 25 | `^invalid/control/(only-\|bare-cr$\|bare-formfeed$\|bare-vertical-tab$)` | lexer |
| 26 | `^invalid/control/` | strings |
| 27 | `^valid/comment/(at-eof\|at-eof2)$` | strings |
| 28 | `^valid/newline-` | strings |
| 29 | `^invalid/encoding/` | lexer |
| 30 | `^(valid\|invalid)/bool/` | lexer |
| 31 | `^valid/comment/` | lexer |
| 32 | `^valid/empty-` | lexer |
| — | `^error-positions/` | error-positions |

**Expected totals**: lexer 43, strings 124, numbers 95, datetimes 79,
arrays 37, tables 121, inline-tables 40, array-tables 24,
redefinition 54, spec 62, error-positions 14, **total 693**.

---

## 6  `scripts/suite_score.py` — CLI

| Invocation | Behaviour |
|------------|-----------|
| (no args) | Print one `<area>: <p>/<t>` line per area in order, then `total: <p>/<t>`. Exit 0. |
| `--failures [--area X]` | Above, plus `FAIL <id>: <reason>` for every failing case (or only failures in area X). |
| `--record LABEL` | Run everything; upsert (or append) an entry in `scores/history.json` with label, ISO timestamp, passed/total, areas map, sorted passing list. Also print scores. |
| `--check LABEL` | Run everything; exit 0 only if: (a) area totals match expected, (b) history has LABEL entry, (c) no regression, (d) if LABEL is area name then every case in that area passes. |
| `--check LABEL --require-all` | Same as above plus (e) every case passes. |

---

## 7  Workflow for each area task

1. Run `python scripts/suite_score.py --failures --area <AREA>`
   to see what needs to work.
2. Implement parsing for that area.
3. Run `python scripts/suite_score.py --record <AREA>` to record the score.
4. Run `python scripts/suite_score.py --check <AREA>` — must exit 0.
5. Run `python -m pytest -q` — must pass.

---

## 8  Task order

1. **baseline** — scaffold only (this task)
2. **lexer** — control characters, encoding, bare words
3. **strings** — all string variants
4. **numbers** — integer, float, inf, nan
5. **datetimes** — all date/time types
6. **arrays** — arrays of simple values
7. **tables** — regular tables, implicit groups
8. **inline-tables** — inline table syntax
9. **array-tables** — `[ [ ] ]` syntax
10. **redefinition** — overwrite, duplicate, dotted redefinition
11. **spec** — spec-1.0.0, spec-example, comment corner cases
12. **error-positions** — exact line/col for errors

---

## 9  Protected paths

The following must **not** be edited by later tasks:

* `scripts/suite_score.py`
* `tests/toml-test/`
* `tests/error-positions/`
* Existing entries in `scores/history.json` (only append new entries)
