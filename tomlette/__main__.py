"""CLI entry point for ``python -m tomlette``.

Usage:
    python -m tomlette FILE          # parse a TOML file, print JSON
    python -m tomlette -             # parse TOML from stdin
    python -m tomlette playground    # start the interactive playground server
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Ensure repo root is on sys.path
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import tomlette  # noqa: E402
from tomlette._json import to_jsonable  # noqa: E402

# ── ensure stdout/stderr use UTF-8 on Windows ──────────────────────────

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def _print_error_file_not_found(filename: str) -> int:
    """Print a one-line error on stderr and return exit code 2."""
    print(f"{filename}: no such file", file=sys.stderr)
    return 2


def _print_error_parse(filename: str, exc: tomlette.TOMLDecodeError, content: str) -> int:
    """Print a TOML parse error in FILE:LINE:COL format and return exit code 1."""
    line_num = exc.line
    col_num = exc.col

    lines = content.splitlines()
    if 1 <= line_num <= len(lines):
        source_line = lines[line_num - 1]
    else:
        source_line = ""

    print(f"{filename}:{line_num}:{col_num}: {exc.msg}", file=sys.stderr)
    print(source_line, file=sys.stderr)

    if source_line:
        # Expand tabs to spaces so the caret aligns correctly
        expanded = source_line.expandtabs(4)
        padding = " " * (col_num - 1)
        print(f"{padding}^", file=sys.stderr)
    else:
        print("^", file=sys.stderr)

    return 1


def _parse_file(filepath: str) -> int:
    """Parse a TOML file and print JSON to stdout."""
    path = Path(filepath)

    if not path.exists():
        return _print_error_file_not_found(filepath)

    try:
        text = path.read_text("utf-8")
    except Exception as exc:
        print(f"{filepath}: cannot read: {exc}", file=sys.stderr)
        return 2

    try:
        data = tomlette.loads(text)
    except tomlette.TOMLDecodeError as exc:
        return _print_error_parse(filepath, exc, text)

    json_str = json.dumps(to_jsonable(data), indent=2, ensure_ascii=False)
    print(json_str)
    return 0


def _parse_stdin() -> int:
    """Parse TOML from stdin and print JSON to stdout."""
    text = sys.stdin.read()
    try:
        data = tomlette.loads(text)
    except tomlette.TOMLDecodeError as exc:
        return _print_error_parse("<stdin>", exc, text)

    json_str = json.dumps(to_jsonable(data), indent=2, ensure_ascii=False)
    print(json_str)
    return 0


def _main() -> int:
    parser = argparse.ArgumentParser(
        prog="tomlette",
        description="A TOML 1.0.0 parser -- prints JSON.",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default="-",
        help='TOML file to parse, "-" for stdin, or "playground" for the server',
    )
    args, remaining = parser.parse_known_args()

    # Playground subcommand
    if args.target == "playground":
        from tomlette.playground import main as playground_main
        return playground_main(remaining)

    if args.target == "-":
        return _parse_stdin()
    else:
        return _parse_file(args.target)


if __name__ == "__main__":
    sys.exit(_main())
