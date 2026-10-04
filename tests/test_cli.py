"""Pytest tests for the CLI (``python -m tomlette``).

Uses real subprocesses via ``sys.executable -m tomlette``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run(*args, stdin_data: str | None = None) -> subprocess.CompletedProcess:
    """Run ``python -m tomlette`` as a subprocess.

    Uses binary capture for stdout/stderr to avoid encoding issues on Windows.

    Parameters
    ----------
    *args: CLI arguments after ``tomlette``.
    stdin_data: If provided, piped into the subprocess stdin.

    Returns
    -------
    CompletedProcess with binary ``stdout`` and ``stderr`` attributes.
    """
    env = {**dict(os.environ), "PYTHONIOENCODING": "utf-8"}
    cmd = [sys.executable, "-m", "tomlette"] + list(args)
    result = subprocess.run(
        cmd,
        capture_output=True,
        cwd=str(REPO_ROOT),
        input=stdin_data.encode("utf-8") if stdin_data else None,
        env=env,
    )
    return result


# ── test_parse_file ────────────────────────────────────────────────────


def test_parse_file(tmp_path: Path):
    """Parse a valid TOML file, check stdout is JSON with indent 2, exit 0."""
    toml_file = tmp_path / "test.toml"
    toml_file.write_text('foo = "bar"')

    result = _run(str(toml_file))
    assert result.returncode == 0
    output = result.stdout.decode("utf-8")
    # Verify indent 2 (each line with content has 2-space indentation)
    lines = output.strip().splitlines()
    assert len(lines) == 3  # {, "foo": "bar", }
    # Verify JSON output matches expected
    parsed = json.loads(output)
    assert parsed == {"foo": "bar"}


# ── test_parse_stdin ───────────────────────────────────────────────────


def test_parse_stdin():
    """Parse TOML from stdin using ``-``, check JSON output, exit 0."""
    result = _run("-", stdin_data='hello = "world"\nnum = 42\n')
    assert result.returncode == 0
    parsed = json.loads(result.stdout.decode("utf-8"))
    assert parsed == {"hello": "world", "num": 42}


# ── test_datetime_conversion ───────────────────────────────────────────


def test_datetime_conversion(tmp_path: Path):
    """Parse a TOML file with datetime values, verify exact ISO strings."""
    toml_text = (
        'created = 2024-01-15T10:30:00Z\n'
        'local_dt = 2024-06-01T12:00:00\n'
        'local_date = 2024-03-15\n'
        'local_time = 08:30:00\n'
    )
    toml_file = tmp_path / "test.toml"
    toml_file.write_text(toml_text, encoding="utf-8")

    result = _run(str(toml_file))
    assert result.returncode == 0
    parsed = json.loads(result.stdout.decode("utf-8"))
    # UTC datetime -> isoformat with +00:00 offset
    assert parsed["created"] == "2024-01-15T10:30:00+00:00"
    # Local datetime -> isoformat without offset
    assert parsed["local_dt"] == "2024-06-01T12:00:00"
    # date -> isoformat YYYY-MM-DD
    assert parsed["local_date"] == "2024-03-15"
    # time -> isoformat HH:MM:SS
    assert parsed["local_time"] == "08:30:00"


# ── test_inf_nan_conversion ────────────────────────────────────────────


def test_inf_nan_conversion(tmp_path: Path):
    """Parse TOML with inf, -inf, nan, verify string conversion."""
    toml_text = 'pos_inf = inf\nneg_inf = -inf\nmy_nan = nan\n'
    toml_file = tmp_path / "test.toml"
    toml_file.write_text(toml_text, encoding="utf-8")

    result = _run(str(toml_file))
    assert result.returncode == 0
    parsed = json.loads(result.stdout.decode("utf-8"))
    assert parsed["pos_inf"] == "inf"
    assert parsed["neg_inf"] == "-inf"
    assert parsed["my_nan"] == "nan"


# ── test_broken_on_purpose_error_format ────────────────────────────────


def test_broken_on_purpose_error_format(tmp_path: Path):
    """Parse the 'Broken on purpose' example, verify exact error format
    and exit code 1.  The error should be on line 2 (a real line), not
    a blank trailing line."""
    toml_text = 'good = "first line"\nfoo = = 42\n'
    toml_file = tmp_path / "broken.toml"
    toml_file.write_text(toml_text, encoding="utf-8")

    result = _run(str(toml_file))
    assert result.returncode == 1
    stderr = result.stderr.decode("utf-8")
    lines = stderr.splitlines()

    # First line must match FILE:LINE:COL: MESSAGE pattern
    assert re.search(r"broken\.toml:\d+:\d+:", lines[0]), (
        f"Expected FILE:LINE:COL: pattern in first line: {lines[0]!r}"
    )

    # Second line must be the offending source line "foo = = 42"
    assert lines[1] == "foo = = 42", f"Expected source line, got: {lines[1]!r}"

    # Third line must be the caret line with ^ at the correct column
    # The ^ should appear after spaces matching the column position
    # Extract column from the first line (broken.toml:LINE:COL: msg)
    col_match = re.search(r"broken\.toml:\d+:(\d+):", lines[0])
    assert col_match, f"Could not extract column from: {lines[0]!r}"
    col = int(col_match.group(1))

    # The caret line should have exactly (col - 1) spaces then ^
    caret_line = lines[2]
    assert caret_line == " " * (col - 1) + "^", (
        f"Expected caret line with {col - 1} spaces + '^', got: {caret_line!r}"
    )

    # The ^ should be at the correct column (1-indexed)
    caret_pos = caret_line.index("^")
    assert caret_pos + 1 == col, (
        f"Expected ^ at position {col} (1-indexed), got position {caret_pos + 1}"
    )


# ── test_file_not_found ────────────────────────────────────────────────


def test_file_not_found():
    """Parse a nonexistent file, verify one-line error on stderr, exit 2."""
    result = _run("definitely_not_a_real_file.toml")
    assert result.returncode == 2
    stderr = result.stderr.decode("utf-8").strip()
    # One-line error with "no such file"
    assert "no such file" in stderr.lower()
    # Should be exactly one line
    assert stderr.count("\n") == 0


# ── test_ensure_ascii_false ────────────────────────────────────────────


def test_ensure_ascii_false(tmp_path: Path):
    """Verify non-ASCII characters in values are output as-is."""
    toml_text = 'title = "\u65e5\u672c\u8a9e"\n'
    toml_file = tmp_path / "test.toml"
    toml_file.write_text(toml_text, encoding="utf-8")

    result = _run(str(toml_file))
    assert result.returncode == 0
    # Verify JSON parses correctly with the right value
    parsed = json.loads(result.stdout.decode("utf-8"))
    assert parsed["title"] == "\u65e5\u672c\u8a9e"


# ── test_empty_offending_line_no_extra_blank ───────────────────────────


def test_empty_offending_line_no_extra_blank():
    """When the offending line is empty (error past end of file),
    no extra blank line before the caret."""
    result = _run("-", stdin_data='foo = """\n')
    assert result.returncode == 1
    stderr = result.stderr.decode("utf-8")
    stderr_lines = stderr.splitlines()

    # Header, empty source line, caret — exactly 3 lines
    assert len(stderr_lines) == 3, f"Expected 3 lines, got {len(stderr_lines)}: {stderr_lines!r}"
    assert stderr_lines[1] == "", f"Expected empty source line, got: {stderr_lines[1]!r}"
    assert stderr_lines[2] == "^", f"Expected caret '^', got: {stderr_lines[2]!r}"


# ── test_caret_tab_alignment ──────────────────────────────────────────


def test_caret_tab_alignment():
    """When the offending line starts with a tab, the caret must align
    correctly by expanding tabs to spaces."""
    # tab + 'foo = bar' → error at col 8 (the 'b' in bar, which is invalid)
    result = _run("-", stdin_data='\tfoo = bar\n')
    assert result.returncode == 1
    stderr = result.stderr.decode("utf-8")
    stderr_lines = stderr.splitlines()

    # Header line: <stdin>:1:8: invalid value
    assert stderr_lines[0].startswith("<stdin>:1:8:"), (
        f"Unexpected header: {stderr_lines[0]!r}"
    )

    # Source line preserves the tab
    assert stderr_lines[1] == "\tfoo = bar", f"Unexpected source line: {stderr_lines[1]!r}"

    # Caret line: 7 spaces + ^ (col 8, 1-indexed; tab expanded to 4 spaces)
    # expandtabs(4): \t → "    " (4 spaces), "foo = bar" starts at pos 4
    # col 8 means ^ at 0-indexed 7: "    foo = ^" → 7 chars before ^
    expected_caret = " " * 7 + "^"
    assert stderr_lines[2] == expected_caret, (
        f"Expected caret {expected_caret!r}, got: {stderr_lines[2]!r}"
    )
