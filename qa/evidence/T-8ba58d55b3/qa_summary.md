# VERIFIER Evidence — task T-8ba58d55b3 (scaffold)

All checks AUTO (CLI/script verification; no UI). Verdict: **pass**.

## Gate commands (repo C:/Code/Personal/tomlette)

1. `python scripts/suite_score.py`
   -> exit 0; printed 11 area lines + `total: 0/693`:
      lexer 0/43, strings 0/124, numbers 0/95, datetimes 0/79, arrays 0/37,
      tables 0/121, inline-tables 0/40, array-tables 0/24, redefinition 0/54,
      spec 0/62, error-positions 0/14.

2. `python scripts/suite_score.py --check baseline`
   -> exit 0; same score lines.

3. `python -m pytest -q`
   -> exit 0; "3 passed in 0.15s".

## Verified details

- .gitattributes = exactly: `tests/toml-test/** -text`, `tests/error-positions/** -text`.
- core.autocrlf=true. For `tests/toml-test/valid/newline-crlf.toml`: disk bytes
  = index bytes = HEAD bytes = 30 (no CRLF->LF conversion). `git add --dry-run`
  prints no conversion message. Committed HEAD keeps `\r\n`; `newline-lf.toml` has no CR.
- Re-clone of github.com/toml-lang/toml-test @v2.2.0: HEAD sha
  ce08da1ddb075d1c7596d663c7fcba9a2ae02c5c (exact match). Full byte-for-byte
  compare of tests/ dir: **0 mismatches**; only diffs are worker-added LICENSE
  (byte-identical to official root LICENSE) + VERSION, and official tests/.gitattributes
  (superseded by repo-root .gitattributes).
- files-toml-1.0.0: 679 .toml paths = 205 valid/ + 474 invalid/.
- tests/error-positions/cases.json: 14 cases, correctly JSON-encoded (CRLF, tab,
  backslash-escape, U+00E9).
- suite_score.py: sys.path insert; reads bytes -> tomlette.load(BytesIO); valid=
  no-exception+tagged-equal, invalid=must-raise-TOMLDecodeError (anything else fails);
  32 area regex rules match spec; unmatched id -> exit 2 (verified); EXPECTED_TOTALS
  asserted.
- _compare_tagged smoke-tested: int vs float -> mismatch; bool vs int -> mismatch;
  naive vs aware datetime -> mismatch; datetime vs date -> mismatch; same-type equal -> match.
- --failures --area lexer -> 43 FAIL; --failures --area strings -> 124 FAIL (filter works).
- --check conditions: bad-label exit 1; --require-all exit 1 (0/693); area-name exit 1;
  baseline exit 0.
- --record (temp copy): new label appends; same label upserts (no dup); structure
  keys {label,timestamp,passed,total,areas,passing}; history.json indent=2, trailing
  newline, ISO-8601 UTC timestamp.
- CONTRACT.md (176 lines): API table, value-types table, stdlib/no-tomllib, NOT-YET-
  IMPLEMENTED rule, R1-R4, area rules, CLI, workflow, task order, protected paths.
- README.md: what it is + how to run score script.
- git: working tree clean (orchestrator committed); __pycache__/*.pyc/.pytest_cache
  untracked (covered by .gitignore).
