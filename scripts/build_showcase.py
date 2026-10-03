#!/usr/bin/env python3
"""Build the tomlette showcase: progress.svg + SUMMARY.md from scores/history.json.

Usage:
    python scripts/build_showcase.py              # build showcase files
    python scripts/build_showcase.py --check       # rebuild in memory, diff, exit 0/1
"""

from __future__ import annotations

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# ── constants ────────────────────────────────────────────────────────────
REPO_ROOT = Path(__file__).resolve().parent.parent
HISTORY = REPO_ROOT / "scores" / "history.json"
SHOWCASE = REPO_ROOT / "showcase"
SVG_PATH = SHOWCASE / "progress.svg"
SUMMARY_PATH = SHOWCASE / "SUMMARY.md"
VERSION_PATH = REPO_ROOT / "tests" / "toml-test" / "VERSION"

EXPECTED_LABELS = [
    "baseline", "lexer", "strings", "numbers", "datetimes",
    "arrays", "tables", "inline-tables", "array-tables",
    "redefinition", "spec", "error-positions",
]
MAX_PASSED = 693

# SVG layout
PLOT_LEFT, PLOT_TOP = 110, 80
PLOT_RIGHT, PLOT_BOTTOM = 930, 520
PLOT_W = PLOT_RIGHT - PLOT_LEFT
PLOT_H = PLOT_BOTTOM - PLOT_TOP
# 40 px right margin gives room for callout; 100 px below plot for rotated labels
VIEW_W = PLOT_RIGHT + 40
VIEW_H = PLOT_BOTTOM + 100


# ── helpers ──────────────────────────────────────────────────────────────

def load_history():
    with open(HISTORY, encoding="utf-8") as f:
        return json.load(f)


def _svg_el(tag, attrs=None, text=None):
    """Create an SVG element."""
    el = ET.Element(tag, attrs or {})
    if text is not None:
        el.text = text
    return el


def _line(parent, x1, y1, x2, y2, stroke="#3b82f6", sw=2.5):
    parent.append(_svg_el("line", {
        "x1": str(x1), "y1": str(y1),
        "x2": str(x2), "y2": str(y2),
        "stroke": stroke, "stroke-width": str(sw),
        "stroke-linecap": "round",
    }))


def _circle(parent, cx, cy, r=5, fill="#3b82f6", stroke="#fff", sw=2):
    parent.append(_svg_el("circle", {
        "cx": str(cx), "cy": str(cy), "r": str(r),
        "fill": fill, "stroke": stroke, "stroke-width": str(sw),
    }))


def _text_el(parent, x, y, content, size=11, fill="#1e293b",
             anchor="start", baseline="middle", font="sans-serif"):
    parent.append(_svg_el("text", {
        "x": str(x), "y": str(y),
        "fill": fill, "font-size": str(size),
        "font-family": font,
        "text-anchor": anchor,
        "dominant-baseline": baseline,
    }, text=content))


def _rect(parent, x, y, w, h, fill="#f8fafc"):
    parent.append(_svg_el("rect", {
        "x": str(x), "y": str(y), "width": str(w), "height": str(h),
        "fill": fill,
    }))


def build_svg(data):
    """Return the SVG file content as a UTF-8 string with LF newlines."""
    svg = _svg_el("svg", {
        "xmlns": "http://www.w3.org/2000/svg",
        "viewBox": f"0 0 {VIEW_W} {VIEW_H}",
        "width": "100%",
        "height": "100%",
    })

    # Opaque background
    _rect(svg, 0, 0, VIEW_W, VIEW_H, fill="#ffffff")

    n = len(data)
    points = []
    for i, d in enumerate(data):
        px = PLOT_LEFT + i * (PLOT_W / (n - 1))
        py = PLOT_BOTTOM - (d["passed"] / MAX_PASSED) * PLOT_H
        points.append((px, py, d["passed"]))

    # ── grid lines ──
    y_ticks = [0, 100, 200, 300, 400, 500, 600, 693]
    for yt in y_ticks:
        y = PLOT_BOTTOM - (yt / MAX_PASSED) * PLOT_H
        _line(svg, PLOT_LEFT, y, PLOT_RIGHT, y,
              stroke="#e2e8f0", sw=1)
        _text_el(svg, PLOT_LEFT - 10, y, str(yt),
                 size=10, fill="#64748b", anchor="end", baseline="middle")

    # y-axis label (rotated 90°)
    svg.append(_svg_el("text", {
        "x": str(25), "y": str((PLOT_TOP + PLOT_BOTTOM) / 2),
        "fill": "#334155", "font-size": "12",
        "font-family": "sans-serif",
        "text-anchor": "middle",
        "dominant-baseline": "middle",
        "transform": f"rotate(-90, 25, {(PLOT_TOP + PLOT_BOTTOM) / 2})",
    }, text="passed cases"))

    # ── axes ──
    _line(svg, PLOT_LEFT, PLOT_BOTTOM, PLOT_RIGHT, PLOT_BOTTOM,
          stroke="#94a3b8", sw=1.5)
    _line(svg, PLOT_LEFT, PLOT_TOP, PLOT_LEFT, PLOT_BOTTOM,
          stroke="#94a3b8", sw=1.5)

    # ── x-axis labels ──
    label_y = PLOT_BOTTOM + 18
    for i, d in enumerate(data):
        px = PLOT_LEFT + i * (PLOT_W / (n - 1))
        # Rotate labels 45 degrees for readability
        _text_el(svg, px, label_y, d["label"],
                 size=10, fill="#475569",
                 anchor="end", baseline="hanging",
                 font="sans-serif")
        svg[-1].set("transform", f"rotate(-45, {px}, {label_y})")

    # ── title ──
    _text_el(svg, (PLOT_LEFT + PLOT_RIGHT) / 2, 30,
             "tomlette: toml-test cases passing after each task",
             size=16, fill="#0f172a", anchor="middle", baseline="middle")

    # ── line chart ──
    for i in range(len(points) - 1):
        x1, y1, _ = points[i]
        x2, y2, _ = points[i + 1]
        _line(svg, x1, y1, x2, y2, stroke="#3b82f6", sw=2.5)

    # ── markers and labels ──
    # For points very near the top (above y=92), place value label below
    # the marker so it does not sit on or above the top gridline.
    for px, py, val in points:
        _circle(svg, px, py, r=5, fill="#3b82f6", stroke="#fff", sw=2)
        if val != 0 and py < 92:
            offset = 18  # below marker
        else:
            offset = -12  # above marker
        _text_el(svg, px, py + offset, str(val),
                 size=10, fill="#0f172a",
                 anchor="middle", baseline="middle")

    # ── final value callout ──
    # Place below the last marker label to avoid overlap with the marker.
    lx, ly, lv = points[-1]
    # The last marker label is at ly + (18 if ly<92 else -12).
    # The marker circle bottom is at ly + 5.  Place the callout box well
    # below everything: y = ly + 36.
    callout_box_y = ly + 36
    callout_text_y = callout_box_y + 14  # centre of 28px-high box
    # Highlight box
    _rect(svg, lx - 30, callout_box_y, 60, 28, fill="#dcfce7")
    svg[-1].set("rx", "4")
    svg[-1].set("stroke", "#22c55e")
    svg[-1].set("stroke-width", "1.5")
    _text_el(svg, lx, callout_text_y,
             f"{MAX_PASSED} / {MAX_PASSED}",
             size=13, fill="#166534",
             anchor="middle", baseline="middle")

    # ── SVG namespace handling ──
    ET.indent(svg, space="  ")
    xml_bytes = ET.tostring(svg, encoding="unicode", xml_declaration=False)
    # Ensure starts with <?xml ?>
    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_bytes
    # Guarantee LF
    return xml_str.replace("\r\n", "\n")


def build_summary(data):
    """Return the SUMMARY.md content as a UTF-8 string with LF newlines."""
    lines: list[str] = []

    # Read VERSION
    ver_text = VERSION_PATH.read_text(encoding="utf-8").strip()
    parts = ver_text.split(None, 1)
    tag = parts[0] if parts else "unknown"
    commit = parts[1] if len(parts) > 1 else "unknown"

    lines.append(f"# tomlette — Score Summary\n")
    lines.append(
        f"`tomlette` is a pure-Python TOML 1.0.0 parser (standard library only) "
        f"scored against the [toml-test](https://github.com/toml-lang/toml-test) "
        f"suite **{tag}** ({commit[:12]}), the official interoperability test suite.\n"
    )
    lines.append("")
    lines.append("![progress](progress.svg)\n")

    # ── Per-area table ──
    last = data[-1]
    area_order = [
        "lexer", "strings", "numbers", "datetimes", "arrays",
        "tables", "inline-tables", "array-tables", "redefinition",
        "spec", "error-positions",
    ]
    lines.append("| Area | Passed | Total | % |")
    lines.append("| --- | ---: | ---: | ---: |")
    for a in area_order:
        s = last["areas"][a]
        pct = s["passed"] / s["total"] * 100 if s["total"] else 0
        lines.append(f"| {a} | {s['passed']} | {s['total']} | {pct:.1f} |")
    total_pct = last["passed"] / last["total"] * 100 if last["total"] else 0
    lines.append(
        f"| **Total** | **{last['passed']}** | **{last['total']}** | **{total_pct:.1f}** |"
    )
    lines.append("")

    # ── History table ──
    lines.append("| Task | Passed | Gained |")
    lines.append("| --- | ---: | ---: |")
    prev = 0
    for d in data:
        gain = d["passed"] - prev
        lines.append(f"| {d['label']} | {d['passed']} | {gain} |")
        prev = d["passed"]
    lines.append("")
    lines.append(f"**Result:** {last['passed']} / {last['total']} — all cases pass.\n")

    return "\n".join(lines) + "\n"


# ── checks ───────────────────────────────────────────────────────────────

def run_history_checks(data):
    """Return list of failure messages for history checks (a) and (b)."""
    msgs: list[str] = []

    if not data:
        msgs.append("History is empty")
        return msgs

    # (a) exact labels
    actual_labels = [d["label"] for d in data]
    if actual_labels != EXPECTED_LABELS:
        msgs.append(f"Labels mismatch: got {actual_labels}, expected {EXPECTED_LABELS}")

    # (b) boundary + monotonicity
    if data[0]["passed"] != 0:
        msgs.append(f"First entry passed={data[0]['passed']}, expected 0")
    last = data[-1]
    if last["passed"] != 693 or last["total"] != 693:
        msgs.append(f"Last entry: passed={last['passed']}, total={last['total']}; expected 693/693")
    for i in range(1, len(data)):
        if data[i]["passed"] < data[i - 1]["passed"]:
            msgs.append(f"Non-monotonic at entry {i}: {data[i]['passed']} < {data[i-1]['passed']}")

    return msgs


# ── main ─────────────────────────────────────────────────────────────────

def main():
    data = load_history()

    if "--check" in sys.argv:
        # Run checks on history
        check_msgs = run_history_checks(data)
        if check_msgs:
            for m in check_msgs:
                print(f"FAIL: {m}", file=sys.stderr)
            sys.exit(1)

        # Build in memory
        svg_content = build_svg(data)
        md_content = build_summary(data)

        ok = True

        # (c) file contents match
        for path, expected in [(SVG_PATH, svg_content), (SUMMARY_PATH, md_content)]:
            if not path.exists():
                print(f"FAIL: {path} does not exist", file=sys.stderr)
                ok = False
            else:
                try:
                    actual = path.read_text(encoding="utf-8").replace("\r\n", "\n")
                except FileNotFoundError:
                    print(f"FAIL: {path} does not exist", file=sys.stderr)
                    ok = False
                    continue
                if actual != expected:
                    print(f"FAIL: {path} content mismatch (rebuild differs)", file=sys.stderr)
                    ok = False

        # (d) SVG parses and contains every passed count and task label as text
        try:
            ET.fromstring(svg_content)
            # SVG parses OK
        except ET.ParseError as e:
            print(f"FAIL: SVG parse error: {e}", file=sys.stderr)
            ok = False
        else:
            for d in data:
                if str(d["passed"]) not in svg_content:
                    print(f"FAIL: SVG missing text '{d['passed']}'", file=sys.stderr)
                    ok = False
                if d["label"] not in svg_content:
                    print(f"FAIL: SVG missing label text '{d['label']}'", file=sys.stderr)
                    ok = False

        # (e) SUMMARY.md contains every area row and 693/693
        try:
            summary_text = SUMMARY_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
        except FileNotFoundError:
            print(f"FAIL: {SUMMARY_PATH} does not exist", file=sys.stderr)
            ok = False
            summary_text = ""

        area_order = [
            "lexer", "strings", "numbers", "datetimes", "arrays",
            "tables", "inline-tables", "array-tables", "redefinition",
            "spec", "error-positions",
        ]
        for a in area_order:
            if f"| {a} |" not in summary_text:
                print(f"FAIL: SUMMARY.md missing area '{a}'", file=sys.stderr)
                ok = False
        if "693/693" not in summary_text and "693 / 693" not in summary_text:
            print("FAIL: SUMMARY.md missing '693/693' or '693 / 693'", file=sys.stderr)
            ok = False

        if ok:
            print("All checks passed.")
            sys.exit(0)
        else:
            sys.exit(1)
    else:
        # Normal mode: write files
        SHOWCASE.mkdir(parents=True, exist_ok=True)
        svg_content = build_svg(data)
        md_content = build_summary(data)
        SVG_PATH.write_bytes(svg_content.encode("utf-8"))
        SUMMARY_PATH.write_bytes(md_content.encode("utf-8"))
        print(f"Wrote {SVG_PATH}")
        print(f"Wrote {SUMMARY_PATH}")
        print("Done.")


if __name__ == "__main__":
    main()
