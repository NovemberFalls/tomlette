"""HTTP playground server for tomlette."""

from __future__ import annotations

import json
import os
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import tomlette
from tomlette import TOMLDecodeError

from tomlette._json import to_jsonable

# ---------------------------------------------------------------------------
# Repository root (one parent above the tomlette package directory)
# ---------------------------------------------------------------------------
_PKG_DIR = Path(tomlette.__file__).parent
REPO_ROOT = _PKG_DIR.parent

# ---------------------------------------------------------------------------
# HTML content (loaded once at module import)
# ---------------------------------------------------------------------------

HTML = str(Path(__file__).with_name("playground.html").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Example TOML documents
# ---------------------------------------------------------------------------

EXAMPLE_PROJECT = """\
[project]
name = "my-project"
version = "1.0.0"
description = "A sample project"
requires-python = ">=3.9"
license = { text = "MIT" }

[project.optional-dependencies]
dev = [ "pytest", "black" ]
docs = [ "sphinx", "sphinx-rtd-theme" ]

[project.scripts]
my-cli = "my_project:main"

[tool.black]
line-length = 88
target-version = [ "py39", "py310", "py311" ]

[[tool.pytest.ini_options]]
minversion = "7.0"
testpaths = [ "tests" ]
"""

EXAMPLE_SERVER = """\
[server]
host = "0.0.0.0"
port = 8080
max_connections = 1000
enable_ssl = true
timeout = 30.5
location = { city = "Toronto", country = "CA" }

[server.database]
url = "postgres://localhost:5432/db"
pool_size = 10

[server.scheduler]
start = 2024-01-01T00:00:00Z
daily = 2024-06-15
"""

EXAMPLE_EVERY_TYPE = """\
# String
str = "Hello, TOML!"

# Integer
int = 42

# Float
float = 3.14159

# Boolean
bool = true

# Datetime
datetime = 2024-01-15T10:30:00Z

# Date
date = 2024-01-15

# Time
time = 10:30:00

# Array
array = [ 1, 2, 3, "four" ]

# Inline table
inline = { x = 1, y = 2 }

# Table
[table]
key = "value"

# Array of tables
[[items]]
name = "first"

[[items]]
name = "second"
"""

EXAMPLE_BROKEN = """\
good = "first line"
foo = = 42
"""

EXAMPLES = [
    {"name": "Project file", "toml": EXAMPLE_PROJECT},
    {"name": "Server config", "toml": EXAMPLE_SERVER},
    {"name": "Every value type", "toml": EXAMPLE_EVERY_TYPE},
    {"name": "Broken on purpose", "toml": EXAMPLE_BROKEN},
]

EXAMPLES_JSON = json.dumps(EXAMPLES, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Suite helpers
# ---------------------------------------------------------------------------

def _import_suite():
    """Import *scripts/suite_score.py* as a module and return it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "suite_score", REPO_ROOT / "scripts" / "suite_score.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_suite():
    """Return (passed, total) from the toml-test suite."""
    suite_dir = REPO_ROOT / "tests" / "toml-test"
    if not suite_dir.is_dir():
        return None, None

    mod = _import_suite()

    suite_ids = mod._collect_suite_cases()
    passed = 0
    total = len(suite_ids)

    for cid in suite_ids:
        ok, _ = mod._run_suite_case(cid)
        if ok:
            passed += 1

    error_cases = mod._collect_error_cases()
    total += len(error_cases)

    for name, toml_text, line, col in error_cases:
        ok, _ = mod._run_error_case(name, toml_text, line, col)
        if ok:
            passed += 1

    return passed, total


# ── Request handler ────────────────────────────────────────────────────

class _Handler(BaseHTTPRequestHandler):
    """Playground request handler."""

    # Suppress per-request logging to stderr.
    def log_message(self, format, *args):  # type: ignore[override]
        pass

    # -- routing -----------------------------------------------------------

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/":
            self._serve_index()
        elif path == "/examples":
            self._serve_examples()
        elif path == "/suite":
            self._serve_suite()
        else:
            self._send(404, "Not found", content_type="text/plain")

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/parse":
            self._handle_parse()
        else:
            self._send(404, "Not found", content_type="text/plain")

    # -- handlers ----------------------------------------------------------

    def _serve_index(self):
        self._send(200, HTML, content_type="text/html; charset=utf-8")

    def _serve_examples(self):
        self._send(200, EXAMPLES_JSON, content_type="application/json")

    def _serve_suite(self):
        passed, total = _run_suite()
        body = json.dumps({"passed": passed, "total": total})
        self._send(200, body, content_type="application/json")

    def _handle_parse(self):
        content_length = int(self.headers.get("Content-Length", 0))

        # 1 MB limit (1048576 bytes)
        if content_length > 1_048_576:
            self.send_response(413)
            self.end_headers()
            return

        body_bytes = self.rfile.read(content_length) if content_length > 0 else b""

        # Try UTF-8 decode
        try:
            body = body_bytes.decode("utf-8")
        except UnicodeDecodeError:
            self._send_json(200, {
                "ok": False,
                "msg": "the text is not valid UTF-8",
                "line": 1,
                "col": 1,
            })
            return

        # Parse
        try:
            result = tomlette.loads(body)
            self._send_json(200, {
                "ok": True,
                "value": to_jsonable(result),
            })
        except TOMLDecodeError as exc:
            self._send_json(200, {
                "ok": False,
                "msg": exc.msg,
                "line": exc.line,
                "col": exc.col,
            })

    # -- helpers -----------------------------------------------------------

    def _send(self, code, body, *, content_type="text/plain"):
        """Send *body* (str or bytes) with *code* and *content_type*."""
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), content_type="application/json")


# ── Server factory ─────────────────────────────────────────────────────

class _Server(ThreadingHTTPServer):
    """Server with allow_reuse_address=False so a busy port raises OSError.

    On Windows this avoids SO_REUSEADDR allowing a second bind to the same
    port (SO_EXCLUSIVEADDRUSE is enforced instead).  Tests can occupy a
    port with ``make_server`` and confirm the fallback picks the next one.
    """

    allow_reuse_address = False


def make_server(port=0):
    """Return a server bound to 127.0.0.1 at *port*.

    If *port* is 0, the kernel picks a free port.
    The server is *not* started.
    """
    server = _Server(("127.0.0.1", port), _Handler)
    return server


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main(argv=None):
    """Start the playground server and block.

    Uses ``--port N`` for the port (defaults to 8765).
    If the default port is busy, tries the next ports up to 8785.
    Prints ``http://127.0.0.1:PORT/`` on stdout and flushes.
    Unless ``--no-browser``, opens the URL with ``webbrowser.open``.
    """
    port = 8765
    no_browser = False

    if argv is None:
        argv = sys.argv[1:]

    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--no-browser":
            no_browser = True
            i += 1
        elif arg == "--port":
            i += 1
            if i < len(argv):
                try:
                    port = int(argv[i])
                except ValueError:
                    print(f"Invalid port: {argv[i]}", file=sys.stderr)
                    sys.exit(1)
            else:
                print("--port requires a value", file=sys.stderr)
                sys.exit(1)
            i += 1
        else:
            # Ignore other positional arguments
            i += 1

    last_exc = None
    for try_port in (port, *range(port + 1, 8786)):
        try:
            server = make_server(try_port)
            port = try_port
            break
        except OSError as exc:
            last_exc = exc
            continue
    else:
        print(f"Could not bind to any port from {port} to 8785", file=sys.stderr)
        if last_exc:
            print(last_exc, file=sys.stderr)
        sys.exit(1)

    url = f"http://127.0.0.1:{port}/"
    print(url, flush=True)

    if not no_browser:
        webbrowser.open(url)

    server.serve_forever()


if __name__ == "__main__":
    main()
