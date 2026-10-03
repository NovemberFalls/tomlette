#!/usr/bin/env python3
"""suite_score.py — run the toml-test 1.0.0 suite and score tomlette.

Usage:
    python scripts/suite_score.py                 # print area scores
    python scripts/suite_score.py --failures       # plus failing cases
    python scripts/suite_score.py --failures --area X   # only failing in area X
    python scripts/suite_score.py --record LABEL     # record score
    python scripts/suite_score.py --check LABEL      # verify score
    python scripts/suite_score.py --check LABEL --require-all  # require 100 %
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from datetime import date, datetime, time, timezone
from pathlib import Path

# ── repo root ──────────────────────────────────────────────────────────
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tomlette  # noqa: E402  (must be after sys.path insert)

# ── paths ──────────────────────────────────────────────────────────────
FILES_TOML_100 = REPO_ROOT / "tests" / "toml-test" / "files-toml-1.0.0"
ERROR_CASES_JSON = REPO_ROOT / "tests" / "error-positions" / "cases.json"
SCORES_HISTORY = REPO_ROOT / "scores" / "history.json"

# ── area rules (first match wins) ──────────────────────────────────────
AREA_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r'^(valid|invalid)/spec-1\.0\.0/'), 'spec'),
    (re.compile(r'^valid/(example|spec-example-1|spec-example-1-compact|multibyte)$'), 'spec'),
    (re.compile(r'^valid/comment/(everywhere|tricky)$'), 'spec'),
    (re.compile(r'^invalid/(table|key|inline-table)/(duplicate|overwrite|redefine|append-with-dotted-keys|dotted-redefine|super-twice)'), 'redefinition'),
    (re.compile(r'^invalid/array/(extend-defined-aot|extending-table|tables-)'), 'redefinition'),
    (re.compile(r'^(valid|invalid)/table/array-'), 'array-tables'),
    (re.compile(r'^valid/key/(dotted-04|like-date)$'), 'array-tables'),
    (re.compile(r'^valid/inline-table/key-dotted-04$'), 'array-tables'),
    (re.compile(r'^invalid/key/(after-array|no-eol-04)$'), 'array-tables'),
    (re.compile(r'^invalid/table/rrbrace$'), 'array-tables'),
    (re.compile(r'^valid/array/(array-subtables|open-parent-table|table-array-string-backslash)'), 'array-tables'),
    (re.compile(r'^(valid|invalid)/inline-table/'), 'inline-tables'),
    (re.compile(r'^valid/array/(mixed-string-table|nested-inline-table)$'), 'inline-tables'),
    (re.compile(r'^invalid/array/no-close-(table-|0[4-7]$)'), 'inline-tables'),
    (re.compile(r'^invalid/string/missing-quotes-inline-table$'), 'inline-tables'),
    (re.compile(r'^valid/key/start$'), 'inline-tables'),
    (re.compile(r'^invalid/string/(missing-quotes-array|no-open-0[2468])$'), 'arrays'),
    (re.compile(r'^valid/comment/after-literal-no-ws$'), 'numbers'),
    (re.compile(r'^(valid|invalid)/(table|key)/'), 'tables'),
    (re.compile(r'^valid/implicit-'), 'tables'),
    (re.compile(r'^(valid|invalid)/array/'), 'arrays'),
    (re.compile(r'^(valid|invalid)/(datetime|local-date|local-datetime|local-time)/'), 'datetimes'),
    (re.compile(r'^(valid|invalid)/(integer|float)/'), 'numbers'),
    (re.compile(r'^(valid|invalid)/string/'), 'strings'),
    (re.compile(r'^invalid/control/(only-|bare-cr$|bare-formfeed$|bare-vertical-tab$)'), 'lexer'),
    (re.compile(r'^invalid/control/'), 'strings'),
    (re.compile(r'^valid/comment/(at-eof|at-eof2)$'), 'strings'),
    (re.compile(r'^valid/newline-'), 'strings'),
    (re.compile(r'^invalid/encoding/'), 'lexer'),
    (re.compile(r'^(valid|invalid)/bool/'), 'lexer'),
    (re.compile(r'^valid/comment/'), 'lexer'),
    (re.compile(r'^valid/empty-'), 'lexer'),
    (re.compile(r'^error-positions/'), 'error-positions'),
]

EXPECTED_TOTALS: dict[str, int] = {
    'lexer': 43, 'strings': 124, 'numbers': 95,
    'datetimes': 79, 'arrays': 37, 'tables': 121,
    'inline-tables': 40, 'array-tables': 24,
    'redefinition': 54, 'spec': 62,
    'error-positions': 14,
}

AREA_ORDER = [
    'lexer', 'strings', 'numbers', 'datetimes', 'arrays',
    'tables', 'inline-tables', 'array-tables', 'redefinition',
    'spec', 'error-positions',
]

# ── helpers ────────────────────────────────────────────────────────────

def _area_for(case_id: str) -> str:
    """Return the area for a case id, or raise ValueError if unmatched."""
    for pat, area in AREA_RULES:
        if pat.search(case_id):
            return area
    raise ValueError(f"unmatched case id: {case_id}")


def _value_to_tagged(v):
    """Convert a Python value to the toml-test tagged format."""
    # bool MUST be checked before int (bool is a subclass of int)
    if isinstance(v, bool):
        return {"type": "bool", "value": "true" if v else "false"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        if math.isnan(v):
            return {"type": "float", "value": "nan"}
        if math.isinf(v):
            return {"type": "float", "value": "inf" if v > 0 else "-inf"}
        return {"type": "float", "value": str(v)}
    if isinstance(v, datetime):
        # datetime is a subclass of date — check first
        if v.tzinfo is not None:
            return {"type": "datetime", "value": v.isoformat()}
        return {"type": "datetime-local", "value": v.isoformat()}
    if isinstance(v, date):
        return {"type": "date-local", "value": v.isoformat()}
    if isinstance(v, time):
        return {"type": "time-local", "value": v.isoformat()}
    if isinstance(v, str):
        return {"type": "string", "value": v}
    if isinstance(v, list):
        return [_value_to_tagged(x) for x in v]
    if isinstance(v, dict):
        return {k: _value_to_tagged(v2) for k, v2 in v.items()}
    raise TypeError(f"unsupported type: {type(v)}")


_TAGGED_LEAF_TYPES = {
    "bool", "integer", "float", "string",
    "date-local", "time-local", "datetime-local", "datetime",
}


def _is_tagged_leaf(v) -> bool:
    """A tagged leaf is exactly ``{"type": <known type>, "value": <str>}``.

    A plain object is never a leaf, even if it happens to be a table with
    ``type``/``value`` keys: in tagged form every entry of a plain object
    is itself tagged (a dict or list), so ``v["type"]`` / ``v["value"]``
    of a plain object are never bare strings.
    """
    return (
        isinstance(v, dict)
        and set(v) == {"type", "value"}
        and isinstance(v["type"], str)
        and v["type"] in _TAGGED_LEAF_TYPES
        and isinstance(v["value"], str)
    )


def _compare_tagged(expected, got) -> tuple[bool, str]:
    """Compare two tagged structures. Returns (match, reason).

    Both sides must be produced by ``_value_to_tagged``. Comparison is
    type-aware: bool != int, datetime != datetime-local, nan != finite,
    deep object/array equality.
    """
    # Leaf tagged value first: a dict is ambiguous (plain object vs tagged
    # leaf), so classify leaves before structural comparison.
    if _is_tagged_leaf(expected) and _is_tagged_leaf(got):
        et, ev = expected["type"], expected["value"]
        gt, gv = got["type"], got["value"]
        if et != gt:
            return False, f"type tag mismatch: {et} vs {gt}"
        if et == "string":
            ok = ev == gv
            return ok, "" if ok else f"string mismatch: {ev!r} vs {gv!r}"
        if et == "bool":
            ok = ev == gv
            return ok, "" if ok else f"bool mismatch: {ev!r} vs {gv!r}"
        if et == "integer":
            ok = int(ev) == int(gv)
            return ok, "" if ok else f"integer mismatch: {ev} vs {gv}"
        if et == "float":
            if ev == "nan":
                try:
                    ok = math.isnan(float(gv))
                except (ValueError, TypeError):
                    return False, "expected nan, got non-numeric"
            else:
                try:
                    ok = float(ev) == float(gv)
                except (ValueError, TypeError):
                    return False, f"float compare failed: {ev} vs {gv}"
            return ok, "" if ok else f"float mismatch: {ev} vs {gv}"
        if et == "datetime":
            ed = datetime.fromisoformat(ev)
            gd = datetime.fromisoformat(gv)
            ok = ed == gd and ed.utcoffset() == gd.utcoffset()
            return ok, "" if ok else "datetime mismatch: different instant or offset"
        if et == "datetime-local":
            ed = datetime.fromisoformat(ev)
            gd = datetime.fromisoformat(gv)
            ok = ed == gd
            return ok, "" if ok else "datetime-local mismatch"
        if et == "date-local":
            ed = date.fromisoformat(ev)
            gd = date.fromisoformat(gv)
            ok = ed == gd
            return ok, "" if ok else "date-local mismatch"
        if et == "time-local":
            ed = time.fromisoformat(ev)
            gd = time.fromisoformat(gv)
            ok = ed == gd
            return ok, "" if ok else "time-local mismatch"
        return False, f"unknown type tag: {et}"

    if isinstance(expected, dict):
        if not isinstance(got, dict):
            return False, f"expected object, got {type(got).__name__}"
        if set(expected) != set(got):
            return False, f"key mismatch: {sorted(expected)} vs {sorted(got)}"
        for k in expected:
            m, r = _compare_tagged(expected[k], got[k])
            if not m:
                return False, f"{k}: {r}"
        return True, ""

    if isinstance(expected, list):
        if not isinstance(got, list):
            return False, f"expected array, got {type(got).__name__}"
        if len(expected) != len(got):
            return False, f"length mismatch: {len(expected)} vs {len(got)}"
        for i, (e, g) in enumerate(zip(expected, got)):
            m, r = _compare_tagged(e, g)
            if not m:
                return False, f"[{i}]: {r}"
        return True, ""

    # bare scalar
    ok = expected == got
    return ok, "" if ok else f"mismatch: {expected!r} vs {got!r}"


# ── case collection ────────────────────────────────────────────────────

def _collect_suite_cases() -> list[str]:
    """Return the list of suite case IDs from files-toml-1.0.0."""
    text = FILES_TOML_100.read_text("utf-8")
    ids: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line.endswith(".toml"):
            ids.append(line[:-len(".toml")])
    return ids


def _collect_error_cases() -> list[tuple[str, str, int, int]]:
    """Return (name, toml_text, line, col) from cases.json."""
    data = json.loads(ERROR_CASES_JSON.read_text("utf-8"))
    return [(d["name"], d["toml"], d["line"], d["col"]) for d in data]


def _all_case_ids() -> list[str]:
    suite = _collect_suite_cases()
    errors = [f"error-positions/{name}" for name, _, _, _ in _collect_error_cases()]
    return sorted(suite + errors)


def _run_suite_case(case_id: str) -> tuple[bool, str]:
    """Run one toml-test case. Returns (passed, reason)."""
    is_valid = case_id.startswith("valid/")
    toml_path = REPO_ROOT / "tests" / "toml-test" / (case_id + ".toml")
    json_path = REPO_ROOT / "tests" / "toml-test" / (case_id + ".json")

    try:
        data = toml_path.read_bytes()
    except FileNotFoundError:
        return False, f"missing .toml file: {toml_path}"

    try:
        result = tomlette.load(__import__("io").BytesIO(data))
    except tomlette.TOMLDecodeError as exc:
        if is_valid:
            return False, f"TOMLDecodeError: {exc}"
        else:
            return True, ""  # invalid case correctly raised
    except NotImplementedError:
        return False, "NotImplementedError"
    except Exception as exc:
        if is_valid:
            return False, f"exception: {type(exc).__name__}: {exc}"
        else:
            return False, f"unexpected exception (should be TOMLDecodeError): {type(exc).__name__}: {exc}"

    if is_valid:
        # Compare result with expected JSON. The expected file is ALREADY in
        # toml-test's tagged form (scalars are {"type", "value"} objects;
        # tables and arrays are plain objects/lists) — see e.g.
        # tests/toml-test/valid/array/array.json.  Tag ONLY the parse result
        # so both sides share the tagged shape for _compare_tagged.
        try:
            expected_json = json.loads(json_path.read_text("utf-8"))
        except FileNotFoundError:
            return False, f"missing .json file: {json_path}"
        except json.JSONDecodeError as exc:
            return False, f"bad expected JSON: {exc}"

        tagged = _value_to_tagged(result)
        matched, reason = _compare_tagged(expected_json, tagged)
        return matched, "" if matched else reason
    else:
        return False, "invalid case should raise TOMLDecodeError but did not"


def _run_error_case(name: str, toml_text: str, exp_line: int, exp_col: int) -> tuple[bool, str]:
    """Run one error-position case. Returns (passed, reason)."""
    case_id = f"error-positions/{name}"
    try:
        result = tomlette.loads(toml_text)
        return False, f"no exception raised; got {result}"
    except tomlette.TOMLDecodeError as exc:
        if exc.line == exp_line and exc.col == exp_col:
            return True, ""
        return False, f"expected line={exp_line} col={exp_col}, got line={exc.line} col={exc.col}"
    except NotImplementedError:
        return False, "NotImplementedError"
    except Exception as exc:
        return False, f"unexpected {type(exc).__name__}: {exc}"


# ── scoring engine ─────────────────────────────────────────────────────

def _score_all() -> tuple[dict, dict, list[str]]:
    """Run every case. Returns (areas, results_by_id, failing_ids)."""
    # Build expected totals for assertion
    all_ids = _all_case_ids()
    area_counts: dict[str, int] = {}
    area_cases: dict[str, list[str]] = {}
    case_ids_to_areas: dict[str, str] = {}

    for cid in all_ids:
        area = _area_for(cid)
        area_counts[area] = area_counts.get(area, 0) + 1
        area_cases.setdefault(area, []).append(cid)
        case_ids_to_areas[cid] = area

    # Verify expected totals
    actual_total = sum(area_counts.values())
    expected_total = sum(EXPECTED_TOTALS.values())
    if actual_total != expected_total:
        print(f"ERROR: total cases {actual_total} != expected {expected_total}",
              file=sys.stderr)
        # Still continue with what we have

    for area, exp in EXPECTED_TOTALS.items():
        got = area_counts.get(area, 0)
        if got != exp:
            print(f"ERROR: area '{area}' expected {exp}, got {got}", file=sys.stderr)

    # Run all cases
    results: dict[str, tuple[bool, str]] = {}
    suite_cases = _collect_suite_cases()
    error_cases = _collect_error_cases()

    for cid in suite_cases:
        results[cid] = _run_suite_case(cid)

    for name, toml_text, line, col in error_cases:
        cid = f"error-positions/{name}"
        results[cid] = _run_error_case(name, toml_text, line, col)

    # Aggregate per area
    areas: dict[str, dict[str, int]] = {}
    for area in AREA_ORDER:
        cases = area_cases.get(area, [])
        passed = sum(1 for cid in cases if results.get(cid, (False, ""))[0])
        areas[area] = {"passed": passed, "total": len(cases)}

    passing = sorted(cid for cid, (ok, _) in results.items() if ok)
    failing = [cid for cid, (ok, _) in results.items() if not ok]

    return areas, results, failing, case_ids_to_areas, area_cases, actual_total


# ── output helpers ─────────────────────────────────────────────────────

def _print_areas(areas: dict, total_passed: int, total: int) -> None:
    for area in AREA_ORDER:
        a = areas.get(area, {"passed": 0, "total": 0})
        print(f"{area}: {a['passed']}/{a['total']}")
    print(f"total: {total_passed}/{total}")


# ── history helpers ────────────────────────────────────────────────────

def _load_history() -> list[dict]:
    if not SCORES_HISTORY.exists():
        return []
    return json.loads(SCORES_HISTORY.read_text("utf-8"))


def _save_history(history: list[dict]) -> None:
    SCORES_HISTORY.parent.mkdir(parents=True, exist_ok=True)
    SCORES_HISTORY.write_text(
        json.dumps(history, indent=2, sort_keys=False) + "\n", "utf-8")


# ── CLI ────────────────────────────────────────────────────────────────

def main() -> int:
    args = sys.argv[1:]

    show_failures = False
    show_area: str | None = None
    record_label: str | None = None
    check_label: str | None = None
    require_all = False

    i = 0
    while i < len(args):
        a = args[i]
        if a == "--failures":
            show_failures = True
        elif a == "--area":
            i += 1
            show_area = args[i]
        elif a == "--record":
            i += 1
            record_label = args[i]
        elif a == "--check":
            i += 1
            check_label = args[i]
        elif a == "--require-all":
            require_all = True
        else:
            print(f"Unknown arg: {a}", file=sys.stderr)
            return 2
        i += 1

    try:
        areas, results, failing, case_ids_to_areas, area_cases, actual_total = _score_all()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    total_passed = sum(a["passed"] for a in areas.values())
    total_cases = sum(a["total"] for a in areas.values())

    # --record
    if record_label is not None:
        history = _load_history()
        entry = {
            "label": record_label,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "passed": total_passed,
            "total": total_cases,
            "areas": {k: {"passed": v["passed"], "total": v["total"]} for k, v in areas.items()},
            "passing": sorted(cid for cid, (ok, _) in results.items() if ok),
        }
        # upsert: replace entry with same label
        updated = False
        for idx, h in enumerate(history):
            if h["label"] == record_label:
                history[idx] = entry
                updated = True
                break
        if not updated:
            history.append(entry)
        _save_history(history)

    # --check
    if check_label is not None:
        # print score lines
        _print_areas(areas, total_passed, total_cases)

        conditions_ok = True

        # (a) area totals equal expected
        for area, exp in EXPECTED_TOTALS.items():
            got = areas.get(area, {}).get("total", 0)
            if got != exp:
                print(f"FAIL area total: {area} expected {exp}, got {got}",
                      file=sys.stderr)
                conditions_ok = False

        # (b) history has entry labelled LABEL
        history = _load_history()
        has_label = any(h["label"] == check_label for h in history)
        if not has_label:
            print(f"FAIL: no history entry for label '{check_label}'",
                  file=sys.stderr)
            conditions_ok = False

        # (c) no regression: every case in union of ALL passing lists passes now
        all_passing: set[str] = set()
        for h in history:
            all_passing.update(h.get("passing", []))
        regressed = sorted(cid for cid in all_passing if not results.get(cid, (False, ""))[0])
        if regressed:
            for cid in regressed:
                print(f"FAIL regression: {cid}", file=sys.stderr)
            conditions_ok = False

        # (d) if LABEL is an area name, every case of that area passes
        if check_label in AREA_ORDER:
            cases_in_area = area_cases.get(check_label, [])
            for cid in cases_in_area:
                if not results.get(cid, (False, ""))[0]:
                    print(f"FAIL {check_label}: {cid} did not pass", file=sys.stderr)
                    conditions_ok = False
            if cases_in_area and all(results.get(cid, (False, ""))[0] for cid in cases_in_area):
                pass  # all good
        # note: (d) is silent when check_label is NOT an area name

        # (e) --require-all => every case passes
        if require_all and total_passed != total_cases:
            print(f"FAIL: {total_passed}/{total_cases} cases passed (require-all)",
                  file=sys.stderr)
            conditions_ok = False

        return 0 if conditions_ok else 1

    # normal run
    if show_failures:
        _print_areas(areas, total_passed, total_cases)
        for cid in sorted(results):
            ok, reason = results[cid]
            if not ok:
                if show_area is not None:
                    if case_ids_to_areas.get(cid) != show_area:
                        continue
                print(f"FAIL {cid}: {reason}")
    else:
        _print_areas(areas, total_passed, total_cases)

    return 0


if __name__ == "__main__":
    sys.exit(main())
