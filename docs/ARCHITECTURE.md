# Architecture

## Overview

tomlette is a hand-written recursive-descent TOML 1.0.0 parser built in
incremental areas.  The public entry points (`tomlette.loads`,
`tomlette.load`) are thin wrappers that decode the input and delegate to the
internal parser class.

## File layout

```
tomlette/
├── __init__.py          # Public API: loads(), load(), TOMLDecodeError
└── _parser.py           # Internal parser: _Parser class + helpers
```

### `tomlette/__init__.py`

Exports three public symbols:

| Symbol | Purpose |
|--------|---------|
| `TOMLDecodeError(msg, line, col)` | A `ValueError` subclass with `.msg`, `.line`, `.col` attrs |
| `load(fp: BinaryIO) -> dict` | Reads bytes, decodes strict UTF-8 (rejects bad
   UTF-8, surrogates; strips a single leading BOM; allows U+FEFF in-text),
   then delegates to `_Parser` |
| `loads(s: str) -> dict` | Delegates to `_Parser` |

### `tomlette/_parser.py`

Core parser module, organised as:

1. **`_index_to_line_col(text, idx) -> (line, col)`** — pure helper that maps a
   0-based character index to a 1-based ``(line, col)`` tuple.  Lines are broken
   by LF or CRLF; bare CR does **not** start a new line.  Column counts Unicode
   code points (each Python `str` character is one code point).

2. **`_Parser` class** — cursor-based recursive-descent parser.

   State: `text` (the decoded str), `pos` (integer cursor into `text`),
   `_line` / `_col` (1-based, incrementally updated on every `_advance()`).

   **Table data model** — for redefinition tracking:

   * `_current_target` — reference to the dict where the current key-value
     pair will be stored.  Initially the root result dict; updated by table
     headers so that keys after `[a.b]` go into `result["a"]["b"]`.
   * `_current_target_path` — full dotted path from root to
      `_current_target` (`None` when at root).  Updated by table
      headers so that dotted-key ownership records use the correct
      full path (e.g. `b.c = 1` under `[x]` records `"x.b"` not
      `"b"`).
   * `_table_owners` — maps FULL dotted paths from root (e.g.
      `"x.b.c"`) to their creation kind.  Four possible kinds:
      `"header"` (explicitly created by a table header),
      `"dotted"` (created by a dotted key `a.b.c = 1`),
      `"implicit"` (intermediate table auto-created by a sub-table
      header), or `"inline"` (frozen value from an inline table).
      The redefinition area uses this map to detect illegal
      table re-openings.

   **Redefinition rules enforced by the data model** (R4 — first char of the
   offending key):

   | Rule | When it fires | Error raised |
   |------|--------------|--------------|
   | Duplicate key in table | A bare or quoted key is assigned a second time in the same table (both bare and quoted spellings of the same name resolve to the same key) | `TOMLDecodeError("duplicate key", …)` |
   | Duplicate table header | A `[name]` header is encountered where the final path already has an owner other than `"implicit"` (e.g. a previous header or a dotted key defined it) | `TOMLDecodeError("duplicate key in table header", …)` |
   | Header on non-table | A table header names a key that currently holds a non-dict value (e.g. `[a]` then `[a.b]` where `a.b = 1`) | `TOMLDecodeError("cannot create sub-table …", …)` |
   | Dotted key into header table | A dotted key traverses through an intermediate path whose owner is `"header"` (the table was explicitly defined by a header elsewhere) | `TOMLDecodeError("cannot add to table explicitly defined by header via dotted key", …)` |
   | Traverse non-table via dotted key | A dotted key tries to extend a path where an intermediate component holds a non-dict value (e.g. `a.b = 1` then `a.b.c = 2`) | `TOMLDecodeError("cannot create sub-table …", …)` |
   | Inline table frozen | Nothing may add keys or sub-tables to an inline table (or its intermediate sub-tables) after it is created — neither by a subsequent table header nor by a dotted key | `TOMLDecodeError("cannot reopen inline table …", …)` or `"cannot extend inline table with dotted key", …)` |
   | Super-table defined twice | An implicitly created super-table may be explicitly defined by a header **once** (owner upgrades from `"implicit"` to `"header"`), but a **second** header for the same table raises duplicate | `TOMLDecodeError("duplicate key in table header", …)` |
   | `[[a]]` on non-array | `[[a]]` may not be used on a key that holds a static array, an inline table, a plain table defined by `[a]`, or a non-table value | `TOMLDecodeError("expected array of tables …", …)`

   Public entry point:

   - `parse() -> dict` — iterates over blank lines, comments, table
     headers (`[name]`), and `key = value` pairs; returns a nested
     `dict`.

   Private helpers (all advance the cursor):

   | Method | Role |
   |--------|------|
   | `_skip_ws()` | skip space and tab |
   | `_skip_ws_and_newlines()` | skip space, tab, LF, CRLF; stop on bare CR |
   | `_skip_comment()` | skip from `#` to end of line (does not consume line-ending) |
   | `_parse_key()` | read a bare key (`[A-Za-z0-9_-]+`) |
   | `_parse_key_value(result, target)` | parse `key = value`, store in target, enforce EOL |
   | `_parse_quoted_key_value(result, target)` | parse `"key" = value` or `'key' = value` |
   | `_parse_string_value()` | string dispatcher — dispatches to basic / literal / multi-line |
   | `_parse_quoted_key_string()` | parse single-line quoted string (for keys, rejects multi-line) |
   | `_parse_table_header(result, target)` | parse `[name]` header, create nested table, update `_current_target` and `_current_target_path` |
   | `_parse_dotted_key_value(result, target, first_key)` | parse `a.b.c = value`, build nested structure under *target* |
   | `_parse_basic_string()` | double-quoted string with escape processing |
   | `_parse_literal_string()` | single-quoted string, no escapes |
   | `_parse_multiline_basic_string()` | `"""..."""` with escapes and line-ending backslash |
   | `_parse_multiline_literal_string()` | `'''...'''`, no escapes |
   | `_parse_basic_escape()` | resolve `\b`, `\t`, `\n`, `\f`, `\r`, `\"`, `\\` |
   | `_parse_unicode_escape(n)` | resolve `\uXXXX` or `\UXXXXXXXX` with validation |
   | `_parse_value(inline_path)` | **value dispatcher** — one clearly marked hook per value kind.  When *inline_path* is not ``None`` and the value is an inline table, the table is marked frozen (creation kind ``"inline"``) via ``_set_table_owner`` and an attribute ``_frozen`` on the ``dict``. |

   Table-ownership helpers (for redefinition tracking):

   | Method | Role |
   |--------|------|
   | `_get_table_owner(path)` | return `"header"` / `"dotted"` / `"implicit"` / `"inline"` / `None` |
   | `_set_table_owner(path, kind)` | record creation kind (`"header"` / `"dotted"` / `"implicit"` / `"inline"`) |
    | `_full_path(parts)` | build full dotted path from root given current context |

3. **Datetime helpers** — called from the number parser's date/time detection:

    | Method | Role |
    |--------|------|
    | `_looks_like_date(pos)` | `True` if `text[pos] == '-'` and `text[pos+2]` is a digit (date-like) |
    | `_looks_like_time(pos)` | `True` if `text[pos] == ':'` and `text[pos+1]` is a digit (time-like) |
    | `_parse_datetime(err_line, err_col, expect_date)` | top-level dispatcher — delegates to date, time, or date-time parsers |
    | `_parse_local_date(err_line, err_col)` | parse `YYYY-MM-DD`, return `date` (validates month 1-12, day against month/year including leap year) |
    | `_parse_time_value(err_line, err_col, require_seconds)` | parse `HH:MM` or `HH:MM:SS(.frac)`, return `time` |
    | `_parse_offset_value(err_line, err_col)` | parse `Z` / `z` / ±HH:MM, return `timezone` |
    | `_read_fixed_digits(count, err_line, err_col)` | read exactly *count* digits, error on failure |

   Error helpers:

   - `_error(msg)` raises `TOMLDecodeError(msg, self._line, self._col)` at current position
   - `_error_at(line, col, msg)` raises `TOMLDecodeError(msg, line, col)` at a specific position (used for R1 compliance in number parsing)

   | Value kind | First character(s) | Hook status |
   |------------|-------------------|-------------|
   | Boolean | `t`, `f` | **implemented** (exact `true` / `false`) |
   | inf / -inf / nan | `i`, `n` | **implemented** |
   | Strings (basic, literal, multi-line) | `"`, `'` | NotImplementedError |
   | Numbers (int, float, hex, oct, bin) | `0-9`, `+`, `-` | **implemented** |
   | Arrays | `[` | **implemented** |
   | Inline tables | `{` | **implemented** |
   | Anything else | — | `TOMLDecodeError("invalid value")` |

## Plugging in later areas

Each later area extends `_parse_value()` (or the top-level loop in `parse()`):

| Area | Where it plugs in | What it adds |
|------|--------------------|-------------|
| **strings** | `_parse_value()` | `'"'` / `"'"` → basic, multi-line basic, literal, multi-line literal strings |
| **numbers** | `_parse_value()` | digits, `+`, `-` → integers (decimal, hex, oct, bin), floats, inf, nan. Time-like tokens (digit followed by : and digit) raise NotImplementedError. Underscore validation on all numeric forms. |
| **datetimes** | `_parse_value()` | date/time patterns (`YYYY-MM-DD`, `T`, `:`, fractional seconds, `Z`, `±hh:mm`) |
| **arrays** | `_parse_value()` | `'['` → array of values, closing `']'` |
| **inline-tables** | `_parse_value(inline_path)` | `'{'` → inline-table key/value pairs, closing `'}'`.  Caller passes the full dotted path so the inline table is marked frozen (creation kind `"inline"`). Sub-tables built via dotted keys inside are NOT frozen � only actual inline table VALUES (the ``{...}``) are frozen. |
| **tables** | `parse()` loop | `[name]` → table header with dotted key support; tracks `_current_target` and `_table_owners` |
| **array-tables** | `parse()` loop | `[[name]]` → array-of-tables header implemented; resolves against last array element, walks through arrays for sub-tables |
| **redefinition** | `_parse_table_header()` + `_parse_dotted_key_value()` + `_parse_array_table_header()` + key-value stores | Semantic redefinition checks (R4). Duplicate key in same table; duplicate `[name]` header; header on non-table value; dotted key traversing into a table explicitly defined by header (`"header"` owner); dotted key extending through non-table; inline table immutability (frozen by `"inline"` owner); super-table defined twice (implicit → header upgrade, then duplicate); `[[name]]` on non-array. Owner upgraded from `"implicit"` to `"header"` when a header explicitly defines a previously-implicit super-table so the second definition is caught.

The dispatcher in `_parse_value()` uses one `if` block per value kind, each
clearly commented, so that implementing a new area is just replacing the
`raise NotImplementedError(...)` with the real parsing code.
