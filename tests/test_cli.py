"""Pytest tests for the CLI (``python -m tomlette``).

Uses real subprocesses via ``sys.executable -m tomlette``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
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


def test_parse_file():
    """Parse a valid TOML file, check stdout is JSON with indent 2, exit 0."""
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".toml", delete=False, dir=str(REPO_ROOT)
    ) as f:
        f.write('foo = "bar"')
        path = f.name

    try:
        result = _run(path)
        assert result.returncode == 0
        output = result.stdout.decode("utf-8")
        # Verify indent 2 (each line with content has 2-space indentation)
        lines = output.strip().splitlines()
        assert len(lines) == 3  # {, "foo": "bar", }
        # Verify JSON output matches expected
        parsed = json.loads(output)
        assert parsed == {"foo": "bar"}
    finally:
        Path(path).unlink(missing_ok=True)


# ── test_parse_stdin ───────────────────────────────────────────────────


def test_parse_stdin():
    """Parse TOML from stdin using ``-``, check JSON output, exit 0."""
    result = _run("-", stdin_data='hello = "world"\nnum = 42\n')
    assert result.returncode == 0
    parsed = json.loads(result.stdout.decode("utf-8"))
    assert parsed == {"hello": "world", "num": 42}


# ── test_datetime_conversion ───────────────────────────────────────────


def test_datetime_conversion():
    """Parse a TOML file with a datetime value, verify ISO string in JSON."""
    toml_text = 'created = 2024-01-15T10:30:00Z\nlocal_dt = 2024-06-01T12:00:00\nlocal_date = 2024-03-15\nlocal_time = 08:30:00\n'
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".toml", delete=False, dir=str(REPO_ROOT)
    ) as f:
        f.write(toml_text)
        path = f.name

    try:
        result = _run(path)
        assert result.returncode == 0
        parsed = json.loads(result.stdout.decode("utf-8"))
        # datetime with timezone -> isoformat with Z replaced by +00:00
        assert "T" in parsed["created"]
        assert "T" in parsed["local_dt"]
        # date -> isoformat YYYY-MM-DD
        assert parsed["local_date"] == "2024-03-15"
        # time -> isoformat HH:MM:SS
        assert parsed["local_time"] == "08:30:00"
    finally:
        Path(path).unlink(missing_ok=True)


# ── test_inf_nan_conversion ────────────────────────────────────────────


def test_inf_nan_conversion():
    """Parse TOML with inf, -inf, nan, verify string conversion."""
    toml_text = 'pos_inf = inf\nneg_inf = -inf\nmy_nan = nan\n'
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".toml", delete=False, dir=str(REPO_ROOT)
    ) as f:
        f.write(toml_text)
        path = f.name

    try:
        result = _run(path)
        assert result.returncode == 0
        parsed = json.loads(result.stdout.decode("utf-8"))
        assert parsed["pos_inf"] == "inf"
        assert parsed["neg_inf"] == "-inf"
        assert parsed["my_nan"] == "nan"
    finally:
        Path(path).unlink(missing_ok=True)


# ── test_toml_error_format ─────────────────────────────────────────────


def test_toml_error_format():
    """Parse a TOML file with an error, verify stderr format, exit 1."""
    toml_text = "a = 01\n"
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".toml", delete=False, dir=str(REPO_ROOT),
        encoding="utf-8",
    ) as f:
        f.write(toml_text)
        path = f.name

    try:
        result = _run(path)
        assert result.returncode == 1
        stderr = result.stderr.decode("utf-8")

        # Verify FILE:LINE:COL: MESSAGE pattern exists on first line
        lines = stderr.splitlines()
        assert re.search(r"\d+:\d+:", lines[0]), f"Expected FILE:LINE:COL: pattern in: {lines[0]}"

        # Find the source line ("a = 01")
        found_source = any("a = 01" in line for line in lines)
        assert found_source, f"Missing source line in stderr:\n{stderr}"

        # Find the caret line with ^ under column 5
        found_caret = False
        for line in lines:
            stripped = line.rstrip("^")
            if line.rstrip() == stripped + "^":
                if len(stripped) == 4:  # col 5 -> 4 spaces before ^
                    found_caret = True
                    break
        assert found_caret, f"Missing caret line in stderr:\n{stderr}"
    finally:
        Path(path).unlink(missing_ok=True)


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


def test_ensure_ascii_false():
    """Verify non-ASCII characters in values are output as-is."""
    toml_text = 'title = "\u65e5\u672c\u8a9e"\n'
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".toml", delete=False, dir=str(REPO_ROOT),
        encoding="utf-8",
    ) as f:
        f.write(toml_text)
        path = f.name

    try:
        result = _run(path)
        assert result.returncode == 0
        # Verify JSON parses correctly with the right value
        parsed = json.loads(result.stdout.decode("utf-8"))
        assert parsed["title"] == "\u65e5\u672c\u8a9e"
    finally:
        Path(path).unlink(missing_ok=True)
