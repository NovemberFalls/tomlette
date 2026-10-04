"""Pytest tests for the playground server.

Uses ``make_server(0)`` with port 0 for a free port, runs it in a
background thread, and tests with ``urllib.request``.
"""

from __future__ import annotations

import json
import sys
import time
import threading
import urllib.request
import urllib.error

import pytest

from pathlib import Path

import pytest

import tomlette
import tomlette.playground

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def server():
    """Create a playground server on a free port, start in background thread, shut down after test."""
    srv = tomlette.playground.make_server(0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()


# ── helpers ────────────────────────────────────────────────────────────


def _url(server, path: str) -> str:
    port = server.server_address[1]
    return f"http://127.0.0.1:{port}{path}"


def _get(server, path: str) -> tuple[int, bytes]:
    """GET *path*, return (status, body_bytes)."""
    resp = urllib.request.urlopen(_url(server, path))
    return resp.status, resp.read()


def _post(server, path: str, data: bytes) -> tuple[int, bytes]:
    """POST *data* to *path*, return (status, body_bytes)."""
    req = urllib.request.Request(
        _url(server, path),
        data=data,
        headers={"Content-Type": "text/plain"},
        method="POST",
    )
    resp = urllib.request.urlopen(req)
    return resp.status, resp.read()


# ── test_get_root_returns_html ─────────────────────────────────────────


def test_get_root_returns_html(server):
    """GET / returns HTML containing id=\"source\", id=\"result\",
    id=\"status\", id=\"run-suite\".  Also verifies the page makes NO
    external requests: no ``src=`` or ``href=`` pointing to another host.
    """
    status, body = _get(server, "/")
    assert status == 200
    html = body.decode("utf-8")

    for id_name in ("source", "result", "status", "run-suite"):
        assert f'id="{id_name}"' in html, f"Missing id=\"{id_name}\" in HTML"

    # Verify no external URLs — no http:// or https:// links
    assert "http://" not in html, "HTML contains external http:// URL"
    assert "https://" not in html, "HTML contains external https:// URL"

    # Verify the page checks data.ok (not resp.ok) for error handling
    assert "data.ok" in html, "Page should check data.ok for parse result"
    # Verify the page sets data-example attribute on buttons
    assert "data-example" in html, "Page should set data-example on example buttons"


# ── test_parse_success ─────────────────────────────────────────────────


def test_parse_success(server):
    """POST /parse with valid TOML, verify 200 with {\"ok\": true,
    \"value\": {...}}."""
    status, body = _post(server, "/parse", b'server = "localhost"\nport = 8080\n')
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is True
    assert data["value"] == {"server": "localhost", "port": 8080}


# ── test_parse_error ───────────────────────────────────────────────────


def test_parse_error(server):
    """POST /parse with invalid TOML, verify 200 with error details."""
    status, body = _post(server, "/parse", b'a = 01\n')
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is False
    assert "msg" in data
    assert "line" in data
    assert "col" in data
    assert isinstance(data["line"], int)
    assert isinstance(data["col"], int)
    assert data["line"] > 0
    assert data["col"] > 0


# ── test_broken_on_purpose_exact_error_position ────────────────────────


def test_broken_on_purpose_exact_error_position(server):
    """POST /parse with the 'Broken on purpose' example, verify the
    error lands on line 2 (a real line), not a blank trailing line."""
    broken_toml = tomlette.playground.EXAMPLE_BROKEN
    status, body = _post(server, "/parse", broken_toml.encode("utf-8"))
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is False
    # Error must be on line 2 (a real line with content), not line 3
    assert data["line"] == 2, (
        f"Expected error on line 2 (real line), got line {data['line']}"
    )
    assert data["col"] > 0, "Expected col > 0"
    assert "msg" in data and len(data["msg"]) > 0


# ── test_invalid_utf8 ──────────────────────────────────────────────────


def test_invalid_utf8(server):
    """POST /parse with invalid UTF-8 bytes, verify error response."""
    bad_utf8 = b"\xff\xfe"  # invalid UTF-8
    status, body = _post(server, "/parse", bad_utf8)
    assert status == 200
    data = json.loads(body)
    assert data["ok"] is False
    assert data["msg"] == "the text is not valid UTF-8"
    assert data["line"] == 1
    assert data["col"] == 1


# ── test_body_limit ────────────────────────────────────────────────────


def test_body_limit(server):
    """POST /parse with a body over 1 MB, verify status 413."""
    large_body = b"x" * (1_048_577)  # 1 byte over 1 MB limit
    req = urllib.request.Request(
        _url(server, "/parse"),
        data=large_body,
        headers={"Content-Type": "text/plain"},
        method="POST",
    )
    got_413 = False
    try:
        urllib.request.urlopen(req)
    except urllib.error.HTTPError as exc:
        if exc.code == 413:
            got_413 = True
    # On Windows the server may close the connection immediately after
    # sending the 413 headers, causing the client to get
    # ConnectionAbortedError instead of a proper HTTPError.  Retry once
    # with a fresh connection to be sure the server actually sent 413.
    if not got_413:
        try:
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as exc:
            assert exc.code == 413, f"Expected 413, got {exc.code}"
            got_413 = True
    assert got_413, "Expected 413 for body over 1 MB"


# ── test_examples_endpoint ─────────────────────────────────────────────


def test_examples_endpoint(server):
    """GET /examples returns JSON list.  Verify names are in order and
    first three parse as valid TOML, fourth fails."""
    status, body = _get(server, "/examples")
    assert status == 200
    examples = json.loads(body)
    assert len(examples) == 4
    names = [e["name"] for e in examples]
    assert names == [
        "Project file",
        "Server config",
        "Every value type",
        "Broken on purpose",
    ]

    # First three should parse as valid TOML
    for i in range(3):
        toml = examples[i]["toml"]
        result = tomlette.loads(toml)
        assert isinstance(result, dict), f"Example {i} should parse as dict"

    # Fourth ("Broken on purpose") should fail to parse
    broken_toml = examples[3]["toml"]
    with pytest.raises(tomlette.TOMLDecodeError):
        tomlette.loads(broken_toml)


# ── test_suite_endpoint ────────────────────────────────────────────────


def test_suite_endpoint(server):
    """GET /suite returns {\"passed\": 693, \"total\": 693}."""
    status, body = _get(server, "/suite")
    assert status == 200
    data = json.loads(body)
    assert data == {"passed": 693, "total": 693}


# ── test_404 ───────────────────────────────────────────────────────────


def test_404(server):
    """GET /nonexistent returns 404."""
    try:
        urllib.request.urlopen(_url(server, "/nonexistent"))
        assert False, "Expected HTTP error"
    except urllib.error.HTTPError as exc:
        assert exc.code == 404


# ── test_server_binds_127001 ───────────────────────────────────────────


def test_server_binds_127001(server):
    """Verify the server binds to 127.0.0.1 by checking server_address."""
    host, port = server.server_address
    assert host == "127.0.0.1"
    assert isinstance(port, int)
    assert port > 0


# ── test_no_stderr_logging ─────────────────────────────────────────────


def test_no_stderr_logging(server, capfd):
    """Verify that normal requests don't produce stderr output."""
    # Perform a few normal requests
    _get(server, "/")
    _get(server, "/examples")
    _get(server, "/suite")
    _post(server, "/parse", b'key = "value"\n')

    captured = capfd.readouterr()
    # The handler overrides log_message to suppress output,
    # so stderr should be empty (or only contain our own print).
    # Check that there are no HTTP request log lines.
    stderr_text = captured.err
    assert "GET /" not in stderr_text, f"Unexpected GET logged to stderr: {stderr_text!r}"
    assert "POST /parse" not in stderr_text, f"Unexpected POST logged to stderr: {stderr_text!r}"


# ── test_port_fallback ─────────────────────────────────────────────────


def test_port_fallback():
    """When the requested port is occupied, make_server raises OSError
    and main() falls back to the next free port."""
    import subprocess
    import time

    # Occupy port 8765 with make_server
    srv = tomlette.playground.make_server(8765)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    # Give the kernel time to bind the socket
    time.sleep(0.2)
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "tomlette", "playground", "--port", "8765", "--no-browser"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(REPO_ROOT),
        )
        # Wait a bit for it to try ports and print stdout; then kill it
        # (serve_forever() blocks, so we can't use communicate with a timeout
        # — Popen + communicate(timeout) works but communicate hangs waiting
        # for the process to exit; kill is simpler and more reliable).
        try:
            time.sleep(3)
            stdout, stderr = proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()

        out_text = stdout.decode("utf-8")
        # Should have fallen back to 8766 (or later)
        assert "8766" in out_text or "8767" in out_text or "8768" in out_text, (
            f"Expected fallback port in stdout, got: {out_text!r}\nstderr: {stderr.decode('utf-8')!r}"
        )
    finally:
        srv.shutdown()


# ── test_suite_null ────────────────────────────────────────────────────


def test_suite_null(server):
    """When the toml-test suite directory does not exist, /suite returns
    {\"passed\": null, \"total\": null}."""
    # Monkey-patch REPO_ROOT so the suite_dir check fails
    original_repo_root = tomlette.playground.REPO_ROOT
    import pathlib
    tomlette.playground.REPO_ROOT = pathlib.Path("/nonexistent")
    try:
        status, body = _get(server, "/suite")
        assert status == 200
        data = json.loads(body)
        assert data == {"passed": None, "total": None}
    finally:
        tomlette.playground.REPO_ROOT = original_repo_root
