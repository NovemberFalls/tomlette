# QA — T-a599cfb758

> **About this report.** The review chain ran, checked and photographed this work to get you through QA faster, and it is usually right. It is still AI judgement, and it is not a replacement for yours: results depend on how the task was prompted and on your project, and what works reliably for us may not for you. **Treat every AI verdict below as a lead to confirm, not a sign-off.** Your verdicts are recorded, and they are what makes the next report more accurate.

Generated 2026-10-02T21:54:20-04:00 by the review chain.

**Task:** You are working in the repo `tomlette` (you are in its root): a TOML 1.0.0 parser in pure Python 3.11+, standard library only (never import tomllib, tomli or any TOML library), built one spec area at a time against the vendored official toml-test suite. FIRST read docs/CONTRACT.md (public API, value types, the error-position convention R1-R4, protected paths), docs/ARCHITECTURE.md (especially the table data model), the existing code under tomlette/, and the Keys, Table, Inline Table and Array of Tables sections of docs/toml-v1.0.0.md. Extend the existing parser in its style; do not rewrite it.

**Branch:** `plexar/T-a599cfb758` · **commit:** `da4ffacd7ad3` · **chain result:** `approved`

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
| 2 | 1 | approver | opus | **reject** | All 54 redefinition cases pass, the check exits 0 and pytest passes. But one rule the task names explicitly ('a header may not name a key that already holds a non-table value') reports its error at the wrong position, which breaks rule R4 and task rule (3). No suite case covers it. | At tomlette/_parser.py:449, in the table-header code, when the final key already exists but is not a table, the code calls self._error(...), which reports the position after the header has been read. That breaks R4. Repro: 'a=1\n[a]\nx=1\n' gives line 3 col 1 instead of line 2 col 2; '[a]\nb=1\n[a.b]\nx=1\n' gives line 4 col 1 instead of line 3 col 2. Raise TOMLDecodeError("cannot create sub-table |
| 3 | 2 | verifier | prism-ml/Ternary-Bonsai-2-27B | **error** | no parseable verdict in the reply |  |
| 4 | 2 | approver | opus | **approve** | All 54 redefinition cases pass. The score check exits 0, pytest passes, and no case that passed in an earlier history entry now fails. The only failure in the suite (error-positions/bad-escape) has never passed and is outside this area. 27 probes of my own outside the suite confirm the general rules, and each error is reported at the first character of the offending key. |  |

## Evidence the reviewers recorded

**hop 2 (approver)** `python scripts/suite_score.py --check redefinition; echo exit=$?`

```
redefinition: 54/54 ... error-positions: 13/14, total: 692/693, exit=0
```

**hop 2 (approver)** `python scripts/suite_score.py --failures`

```
FAIL error-positions/bad-escape: expected line=1 col=7, got line=1 col=9 (only failure)
```

**hop 2 (approver)** `python -m pytest -q`

```
58 passed in 0.33s
```

**hop 2 (approver)** `python -c: print 'error-positions/bad-escape' in passing for each history entry`

```
False for every entry from baseline to redefinition, so no regression; the array-tables entry had redefinition 49/54
```

**hop 2 (approver)** `28 ad hoc tomlette.loads probes covering every listed rule`

```
every illegal case raised and every legal case loaded; e.g. dup bare/quoted -> line 2 col 1; super twice -> line 3 col 2; dotted into header table -> line 4 col 1; [[a]] on list/inline/table/int -> line 2 col 3; inline dotted -> line 2 col 1
```

**hop 2 (approver)** `tomlette.loads('a=1\n[a]\nx=1\n') and similar`

```
'a=1\n[a]\nx=1\n' -> cannot create sub-table because parent is not a table (line 3, column 1); '[a]\nb=1\n[a.b]\nx=1\n' -> (line 4, column 1); '[a]\nb.c=1\n[a.b.c]\nx=1\n' -> (line 4, column 1). Expected line 2 col 2 and line 3 col 2 per R4.
```

**hop 2 (approver)** `grep -n 'cannot create sub-table' tomlette/_parser.py`

```
line 449: self._error("cannot create sub-table because parent is not a table") in the final-key branch of the table-header code
```

**hop 4 (approver)** `python scripts/suite_score.py --check redefinition; echo exit=$?`

```
redefinition: 54/54 ... error-positions: 13/14, total: 692/693, exit=0
```

**hop 4 (approver)** `python -m pytest -q`

```
58 passed in 0.35s
```

**hop 4 (approver)** `python scripts/suite_score.py --failures`

```
only FAIL error-positions/bad-escape: expected line=1 col=7, got line=1 col=9
```

**hop 4 (approver)** `python script comparing passing sets across scores/history.json entries`

```
bad-escape False in every entry (baseline..redefinition); 'regressions set()'
```

**hop 4 (approver)** `git diff HEAD~2 --stat`

```
docs/ARCHITECTURE.md 22, scores/history.json +746, tomlette/_parser.py 29; no protected paths touched
```

**hop 4 (approver)** `python ad-hoc probe of 27 documents via tomlette.loads`

```
mismatches 0; e.g. 'a=1\n"a"=2' -> duplicate key (line 2, column 1); '[a.b]\nx=1\n[a]\nb.y=2' -> cannot add to table explicitly defined by header via dotted key (line 4, column 1); 'a=[1]\n[[a]]' -> expected array of tables (line 2, column 3); '[a.b]\n[a]\n[a]' -> duplicate key in table header (line 3, column 2); valid: super-after-sub, new subtable under dotted table, AoT subtables, implicit-then-explicit all parse
```

