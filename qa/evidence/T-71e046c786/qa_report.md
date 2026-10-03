# QA Report — tomlette error-positions task (T-71e046c786)

## Gate
- `python scripts/suite_score.py` → 693/693 (exit 0)
- `python scripts/suite_score.py --failures` → no failures
- `python scripts/suite_score.py --check error-positions --require-all` → exit 0
- `python -m pytest -q` → 84 passed
- `python scripts/suite_score.py --record error-positions` → history entry appended

## Key verifications
1. **Suite full score 693/693** across all 11 areas.
2. **New tests**: 26 in `tests/test_error_positions.py` all pass.
3. **Error position conventions R1-R4** verified with edge cases:
   - CRLF: `a = 1\r\nb = 2\r\nc = $\r\n` → line 3, col 5
   - Non-ASCII columns: `a = "héé" x\n` → col 11
   - Tab column: `\tx = ?\n` → col 6
   - No trailing newline: `a = 01` → col 5
   - str(error) format: `leading zero not allowed (line 1, column 5)`
4. **Invalid UTF-8 via load(fp)**: `load(BytesIO(b"\x80"))` → `TOMLDecodeError`, line 1 col 1, msg "invalid UTF-8 encoding"
5. **No leaked exceptions**: 21 nasty inputs all raised `TOMLDecodeError` (no IndexError, OverflowError, RecursionError)
6. **No tomllib imports** in `tomlette/` (only docstring mention)
7. **History entry** appended: label=error-positions, passed=693/total=693, timestamp 2026-10-03T03:01:21+00:00

## Before/After comparison
| Aspect | Before (134715c) | After (current) |
|--------|------------------|-----------------|
| tests/test_error_positions.py | not present | 255 lines, 26 tests |
| README.md usage section | not present | added |
| scores/history.json | 11 entries, last=spec 693/693 | 12 entries, last=error-positions 693/693 |
| suite_score total | 693/693 (all areas) | 693/693 (all areas) |
