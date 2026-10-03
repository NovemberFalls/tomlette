# QA — T-e83ac3c3fe

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-02T21:10:33-04:00 by the review chain.

**Task:** You are working in the repo `tomlette` (you are in its root): a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib, tomli or any TOML library), built one spec area at a time against the vendored official toml-test suite. FIRST read docs/CONTRACT.md (public API, value types, the not-yet-implemented rule, the error-position convention R1-R4, protected paths), docs/ARCHITECTURE.md, the existing code under tomlette/, and the Array of Tables section of docs/toml-v1.0.0.md. Extend the existing parser in its style; do not rewrite it.  YOUR AREA: `array-tables` (24 cas

**Branch:** `plexar/T-e83ac3c3fe` · **commit:** `23bc26a8513d` · **chain result:** `approved`

Record your verdict per case in `/app` (open the task, then *QA cases*), or edit *Your status* here.

## 1 · Seen by the AI: confirm what it claims to see (VISUAL)

None.

## 2 · Needs your eyes: the AI could not capture it (MANUAL)

None.

## 3 · Proven by a command (AUTO: backend smoke)

Re-runnable; these belong in the larger QA as regression checks. Spot-check any you doubt.

None.

**The verifier wrote no cases: NOT RUN. This cannot count as verified.**

## The chain, hop by hop

| hop | attempt | stage | model | verdict | judgement | feedback |
|---|---|---|---|---|---|---|
| 1 | 1 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 2 | 1 | approver | opus | **reject** | Array-of-tables works: 24/24 cases pass, no regressions, pytest passes and no NotImplementedError is left. But the new header errors (redefinition, and passing through a non-table or an empty array) report line+1, column 1, because they are raised after the header line's newline is consumed. That breaks contract rule R4 and the task's rule that every error carries a real line/col, and the next tas | In _parse_array_table_header (tomlette/_parser.py ~451-618), errors raised after the header line was consumed use self._error(), which reports the next line at column 1. Examples: 'a=[1]\n[[a]]' gives line 3 col 1, but R4 requires line 2 col 3. Raise TOMLDecodeError(msg, first_key_line, first_key_col) for: 'expected array of tables at ...' (the static-array / plain-table / inline-table cases), and |
| 3 | 2 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 4 | 2 | approver | opus | **approve** | All 24 array-of-tables cases pass, the regression check exits 0, all 58 tests pass and no NotImplementedError is raised anywhere. Edge-case probes show the headers resolve against the last array element, sub-tables are kept per element, and invalid uses are rejected with real line and column numbers. |  |

## Evidence the reviewers recorded

**hop 2 (approver)** `git status --short; python scripts/suite_score.py --check array-tables; echo EXIT=$?`

```
clean tree; array-tables 24/24, redefinition 49/54, error-positions 12/14, total 686/693; EXIT=0
```

**hop 2 (approver)** `python -m pytest -q`

```
58 passed in 0.28s
```

**hop 2 (approver)** `grep -rn NotImplementedError tomlette/`

```
only comments/docstrings at _parser.py lines 855, 1360, 2328, 2406; no raise statements
```

**hop 2 (approver)** `python scripts/suite_score.py --failures`

```
FAIL error-positions/bad-escape, error-positions/dotted-redefinition, invalid/table/append-with-dotted-keys-01/02/04/08, invalid/table/super-twice (redefinition / error-position cases, none regressed per --check)
```

**hop 2 (approver)** `PYTHONPATH=. python /tmp/t.py (edge-case probes)`

```
per-element sub-tables OK {'fruit': [{'physical': {'c': 1}, 'variety': [{'n': 1}]}, {'physical': {'c': 2}, 'variety': [{'n': 2}]}]}; '[[ a . "b c" ]] # x' OK; '[ [a]]' error L1C3; '[[a] ]' error L1C4; '[[a]] x' error L1C7; 'a=[1]\n[[a]]\n' -> 'expected array of tables at a, got list (line 3, column 1)'; '[a]\n[[a]]\n' -> '(line 3, column 1)'; 'a=[{b=1}]\n[[a]]\n' -> '(line 3, column 1)'; 'a=[{b=1}]\n[a.c]\n' -> 'cannot create sub-table because parent is not a table (line 3, column 1)'; '[[a]]\n[a]\n' -> 'duplicate key in table header (line 2, column 2)'; '[[a]]' at EOF OK
```

**hop 2 (approver)** `grep R[1-4] docs/CONTRACT.md`

```
R4 | Redefinition errors | First character of the offending key (start of dotted key; first key char in table header brackets)
```

**hop 4 (approver)** `python scripts/suite_score.py --check array-tables; echo EXIT=$?`

```
array-tables: 24/24 ... redefinition: 49/54 ... error-positions: 12/14, total: 686/693, EXIT=0
```

**hop 4 (approver)** `python -m pytest -q`

```
58 passed in 0.33s
```

**hop 4 (approver)** `grep -rn NotImplementedError tomlette/`

```
only 4 comment/docstring mentions (lines 850, 1355, 2323, 2401); no raise statements
```

**hop 4 (approver)** `PYTHONPATH=. python /tmp/t.py (22 edge cases)`

```
nest -> {"a": [{"b": [{"x": 1, "c": {"y": 2}}]}, {"b": [{"c": {"y": 3}}]}]}; sub_reuse -> {"f": [{"p": {"c": 1}}, {"p": {"c": 2}}]}; [[ 'a b' . "c" ]] # hi works; aot_on_static/table/inline/int -> ERR line 2 col 3; [a] after [[a]] -> ERR duplicate key line 2 col 2; '[[a] ]' -> ERR missing second ']' col 4; '[ [a]]' -> ERR col 3; '[[]]' -> ERR; junk after ]] -> ERR col 7; no-newline EOF and CRLF OK; no non-TOMLDecodeError exceptions
```

**hop 4 (approver)** `python -c "loads('a=1\n[[a]]\n')" printing e.line, e.col`

```
2 3
```

