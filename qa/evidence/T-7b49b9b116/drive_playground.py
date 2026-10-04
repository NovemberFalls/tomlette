"""Playwright driver: visually verify the tomlette playground UI.
   Exit non-zero if any assert fails.
"""
import sys
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8800/"
EVIDENCE_DIR = Path(__file__).parent


def assert_msg(cond, msg):
    """Fail if `cond` is False."""
    if not cond:
        raise AssertionError(msg)


def _start_server():
    """Start the playground on port 8800 with --no-browser."""
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tomlette",
            "playground",
            "--port",
            "8800",
            "--no-browser",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=str(repo_root),
    )
    time.sleep(3)
    if proc.poll() is not None:
        raise RuntimeError("Server crashed: " + proc.stderr.read().decode())
    return proc


def main():
    proc = None
    browser = None

    try:
        proc = _start_server()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1200, "height": 800})
            page.goto(BASE, wait_until="networkidle")

            # 01: Initial page load
            title = page.title()
            assert_msg("tomlette playground" in title,
                       "Title missing 'tomlette playground': %r" % title)
            page.screenshot(path=str(EVIDENCE_DIR / "01_initial_load.png"))

            # 02: Source panel shows first example
            source = page.locator("#source")
            src_text = source.input_value()
            assert_msg("[project]" in src_text,
                       "Source missing [project]: %r" % src_text)
            page.screenshot(path=str(EVIDENCE_DIR / "02_source_loaded.png"))

            # 03: Result panel shows JSON
            result_el = page.locator("#result")
            result_text = result_el.inner_text()
            assert_msg('"name"' in result_text,
                       "Result missing 'name': %r" % result_text)
            assert_msg("my-project" in result_text,
                       "Result missing 'my-project': %r" % result_text)
            page.screenshot(path=str(EVIDENCE_DIR / "03_result_panel.png"))

            # 04: Status line shows "Valid TOML"
            status = page.locator("#status")
            status_text = status.inner_text()
            assert_msg(status_text == "Valid TOML",
                       "Status wrong: %r" % status_text)
            page.screenshot(path=str(EVIDENCE_DIR / "04_status_valid.png"))

            # 05: Click "Server config" example button
            buttons = page.locator("button[data-example]")
            count = buttons.count()
            assert_msg(count == 4, "Expected 4 example buttons, got %d" % count)
            names = [buttons.nth(i).inner_text() for i in range(4)]
            print("Example buttons:", names)
            assert_msg(names[0] == "Project file", "Button 0 wrong: %r" % names[0])
            assert_msg(names[1] == "Server config", "Button 1 wrong: %r" % names[1])
            assert_msg(names[2] == "Every value type", "Button 2 wrong: %r" % names[2])
            assert_msg(names[3] == "Broken on purpose", "Button 3 wrong: %r" % names[3])

            page.locator("button[data-example='Server config']").click()
            page.wait_for_timeout(400)
            src2 = source.input_value()
            assert_msg("[server]" in src2,
                       "Server config not loaded: %r" % src2[:80])
            page.screenshot(path=str(EVIDENCE_DIR / "05_server_config.png"))

            # 06: Type broken TOML
            source.fill('good = "first"\nbad = = 42')
            page.wait_for_timeout(400)
            result_text2 = result_el.inner_text()
            assert_msg("bad = = 42" in result_text2,
                       "Error result missing offending line: %r" % result_text2)
            assert_msg("^" in result_text2,
                       "No caret marker in result: %r" % result_text2[:200])
            status_text2 = status.inner_text()
            assert_msg("Line 2" in status_text2,
                       "Status missing 'Line 2': %r" % status_text2)
            assert_msg("invalid value" in status_text2,
                       "Status missing 'invalid value': %r" % status_text2)
            page.screenshot(path=str(EVIDENCE_DIR / "06_parse_error.png"))

            # 07: Click status line to select offending character
            status.click()
            page.wait_for_timeout(200)
            sel = page.evaluate("() => [document.getElementById('source').selectionStart, "
                                "document.getElementById('source').selectionEnd]")
            sel_start, sel_end = sel
            assert_msg(sel_start is not None and sel_start > 0,
                       "Selection not set after status click: %s" % sel_start)
            page.screenshot(path=str(EVIDENCE_DIR / "07_status_click.png"))

            # 08: Run the suite
            suite_btn = page.locator("#run-suite")
            btn_label = suite_btn.inner_text()
            assert_msg("Run the 693 official tests" in btn_label,
                       "Run suite button wrong: %r" % btn_label)
            suite_btn.click()
            page.wait_for_timeout(8000)
            suite_el = page.locator("#suite")
            suite_text_mid = suite_el.inner_text()
            page.screenshot(path=str(EVIDENCE_DIR / "08_suite_running.png"))
            page.wait_for_timeout(30000)
            suite_text = suite_el.inner_text()
            assert_msg("693" in suite_text,
                       "Suite result missing 693: %r" % suite_text)
            page.screenshot(path=str(EVIDENCE_DIR / "09_suite_passed.png"))

            # 09: No external URLs in HTML
            html = page.content()
            assert_msg("http://" not in html, "HTML contains http:// external URL")
            assert_msg("https://" not in html, "HTML contains https:// external URL")
            assert_msg('src="http' not in html and "src='http" not in html,
                       "HTML has external src=")
            assert_msg('href="http' not in html and "href='http" not in html,
                       "HTML has external href=")
            page.screenshot(path=str(EVIDENCE_DIR / "10_final_state.png"))

            print("ALL VISUAL ASSERTIONS PASSED")
            print("Suite final text:", suite_text)

    finally:
        if browser:
            try:
                browser.close()
            except Exception:
                pass
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    main()
