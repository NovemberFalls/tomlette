# QA — T-8ba58d55b3

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-01T09:48:03-04:00 by the review chain.

**Task:** You are setting up the repo `tomlette` (you are in its root; it currently holds only README.md, LICENSE, .gitignore and possibly an empty `tomlette/` directory with a stale __pycache__). Goal of the whole project: a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib/tomli or any TOML library), that passes 100% of the official toml-test suite. YOUR task is ONLY the scaffold: package stub, vendored test suite, the scoring script, a tiny pytest file and the contract doc. Do NOT implement any parsing. Later tasks (one per spec area) will fill in the parser and are 

**Branch:** `plexar/T-8ba58d55b3` · **commit:** `b2504641de28` · **chain result:** `LADDER_EXHAUSTED`

Record your verdict per case in `/app` (open the task, then *QA cases*), or edit *Your status* here.

## 1 · Seen by the AI: confirm what it claims to see (VISUAL)

None.

## 2 · Needs your eyes: the AI could not capture it (MANUAL)

| ID | Section | Test | Class | AI verdict | Your status | What the AI observed | Commit | What & how to test |
|---|---|---|---|---|---|---|---|---|
| QA-001 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-002 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-003 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-004 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-005 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-006 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-007 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-008 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-009 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-010 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-011 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |
| QA-012 |  |  | MANUAL | — | PENDING |  | b2504641de |  — expect:  |

## 3 · Proven by a command (AUTO: backend smoke)

Re-runnable; these belong in the larger QA as regression checks. Spot-check any you doubt.

None.

## The chain, hop by hop

| hop | attempt | stage | model | verdict | judgement | feedback |
|---|---|---|---|---|---|---|
| 1 | 1 | verifier | prism-ml/Ternary-Bonsai-2-27B | **fail** | Scaffold is ~95% correct and the GATE passes, but two stated requirements of the<br>  scoring script are unimplemented: (1) --failures --area X does not filter to area X (the flag is<br>  parsed but the value is never used; all areas and a bogus area all print all 693 FAIL lines,<br>  contradicting the worker's own docstring 'list only failures in area X', CONTRACT.md section 6<br>  '(or only fail | Strong scaffold: the GATE passes, all 11 area totals are exact (693 total), the<br>  NOT-YET-IMPLEMENTED stub is correct (NotImplementedError, never TOMLDecodeError), the tagged-JSON<br>  comparator distinguishes every type boundary the spec requires, CRLF/LF bytes survive in the<br>  committed blobs despite autocrlf, the --check/--record/--require-all exit codes are right, and<br>  pytest is gree |
| 2 | 2 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 3 | 3 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |

## Evidence the reviewers recorded

**hop 1 (verifier)** `cd /c/Code/Personal/tomlette && python scripts/suite_score.py; echo EXIT=$?`

```
EXIT=0; prints 'lexer: 0/43 strings: 0/124 numbers: 0/95 datetimes: 0/79
  arrays: 0/37 tables: 0/121 inline-tables: 0/40 array-tables: 0/24 redefinition: 0/54 spec: 0/62
  error-positions: 0/14' then 'total: 0/693'. GATE satisfied; all 11 area totals exactly match the
  spec.
```

**hop 1 (verifier)** `python scripts/suite_score.py --failures | grep -c '^FAIL'; python
  scripts/suite_score.py --failures | grep -c 'NotImplementedError'; python scripts/suite_score.py
  --failures | grep -cE 'missing \`

```
693 FAIL lines; 693 NotImplementedError; 0 file-not-found reasons. All 693
  files present, all correctly failing with NotImplementedError (NOT-YET-IMPLEMENTED rule intact,
  no silent TOMLDecodeError).
```

**hop 1 (verifier)** `python scripts/suite_score.py --failures --area tables | grep -c '^FAIL'; --area
  strings; --area bogus`

```
693, 693, 693 respectively. Expected: 121 for tables, 124 for strings. --area
  flag is parsed but its value is never used — the filter is absent. Contradicts docstring and
  CONTRACT.md.
```

**hop 1 (verifier)** `python scripts/suite_score.py --check baseline; echo EXIT=$?`

```
EXIT=0 with the 12 area/total score lines. --check baseline passes (baseline
  history entry exists, totals match, no regression, no area assertion).
```

**hop 1 (verifier)** `python scripts/suite_score.py --check tables; echo EXIT=$?`

```
EXIT=1 with 'FAIL: no history entry for label tables' and per-case 'FAIL
  tables: <id> did not pass' lines. Correct: no tables entry in history and tables not passing.
```

**hop 1 (verifier)** `python scripts/suite_score.py --check baseline --require-all; echo EXIT=$?`

```
EXIT=1 with 'FAIL: 0/693 cases passed (require-all)'. Correct: not all cases
  pass.
```

**hop 1 (verifier)** `python scripts/suite_score.py --record baseline; python - <<PY ... print
  len(history), label, passed/total, len(passing) PY`

```
Upserts exactly 1 baseline entry: label=baseline, passed/total=0/693,
  timestamp ISO-8601 UTC, areas map with passed/total per area, passing list length 0 (sorted).
  Structure matches contract section 6.
```

**hop 1 (verifier)** `monkeypatch _area_for to raise ValueError for 'zzz/zzz', _all_case_ids to add it,
  run main via sys.argv; catch SystemExit`

```
uncaught ValueError ('unmatched case id: zzz/zzz') -> Python exits 1 with
  traceback. Spec requires exit 2 for unmatched case id. Defect #2.
```

**hop 1 (verifier)** `grep -c '^valid/.*\.toml$' tests/toml-test/files-toml-1.0.0; grep -c
  '^invalid/.*\.toml$' ...; grep -c '\.toml$' ...; python -c
  'print(len(json.load(open("tests/error-positions/cases.json"))))'`

```
205 valid toml, 474 invalid toml, 679 toml total, 14 error-position cases =
  693. 205 valid .json expected-value files. (On-disk 262/484 toml includes 67 1.1.0-only files,
  correctly excluded by files-toml-1.0.0.)
```

**hop 1 (verifier)** `python: from tomlette import loads,load; loads('') and load(BytesIO) raise
  NotImplementedError; TOMLDecodeError('bad syntax',2,3) issubclass of ValueError; str(exc)=="'bad
  syntax (line 2, column 3`

```
loads/load raise NotImplementedError (not TOMLDecodeError) —
  NOT-YET-IMPLEMENTED rule honored. TOMLDecodeError API exactly per contract: ValueError subclass,
  1-based line/col, str format.
```

**hop 1 (verifier)** `python tagged-JSON smoke test (_value_to_tagged/_compare_tagged): int vs float,
  bool vs int, naive vs aware datetime, datetime vs date, nan, nested, key-set`

```
All distinguished as mismatches per spec; nan special-cased via math.isnan;
  aware datetimes compared by instant AND utcoffets(); bool checked before int (subclass); datetime
  before date (subclass); nested dict/list recursion and key-set equality correct.
```

**hop 1 (verifier)** `git show 51bdf42:tests/toml-test/valid/newline-crlf.toml | xxd; git show
  51bdf42:tests/toml-test/valid/newline-lf.toml | grep -c $'\r'`

```
newline-crlf.toml contains 0d0a bytes; newline-lf.toml has 0 CR bytes. CRLF/LF
  bytes preserved in committed blobs despite global core.autocrlf=true (.gitattributes -text on
  test dirs).
```

**hop 1 (verifier)** `python -m pytest -q`

```
3 passed (including the --check baseline subprocess test). pytest green.
```

**hop 1 (verifier)** `git status --short; git diff --cached --quiet`

```
All scaffold files committed in HEAD 51bdf42 ('[plexar] You are setting up the
  repository tomlette'); only working-tree change is scores/history.json with a 2-line
  timestamp-only diff from a second --record run (harmless, unstaged, not a regression).
```

