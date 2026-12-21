"""Regression tests for the privacy rules in vast_capture.py.

Run with: python -m pytest -q scripts/test_vast_capture.py
The browser test uses only the script's local HTML fixture and is skipped with
an explicit reason when Playwright or its Chromium executable is unavailable.
"""
from __future__ import annotations

import ast
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).with_name("vast_capture.py")
SPEC = importlib.util.spec_from_file_location("vast_capture_under_test", SCRIPT)
assert SPEC and SPEC.loader
vc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vc)


@pytest.mark.parametrize("selector", vc.BLUR_SELECTORS)
def test_blur_selectors_are_valid_css(selector):
    """Chromium's selector parser is exercised by the selftest fixture."""
    assert selector.strip()
    assert "\n" not in selector


@pytest.mark.parametrize(
    "value,kind",
    [
        ("shop.owner.fake@example.com", "email"),
        ("a.b+c@sub.example.co.th", "email"),
        ("Balance: $42.00", "balance"),
        ("Credits $1,234.56", "balance"),
        ("account balance - $5", "balance"),
        ("sk-test_FAKEonlyQ7w2e9r4t6y8u1i3", "api_key"),
        ("Bearer abcdefghijklmnop1234", "api_key"),
        ("3f9a" * 16, "api_key"),
        ("Balance", "balance_label"),
        ("Credit balance:", "balance_label"),
    ],
)
def test_sensitive_text_patterns_match(value, kind):
    assert kind in vc.classify_text(value)


@pytest.mark.parametrize(
    "value",
    [vc.DEFAULT_TAG, vc.SELFTEST_NONCE, "29384756", "$0.452/hr", "$1.23", "Billing", "Total $9.10"],
)
def test_safe_text_is_not_matched_by_unscoped_patterns(value):
    assert not vc.classify_text(value)


def test_scoped_money_pattern_covers_currency_amounts():
    pattern = vc.py_regex(vc.SCOPED_PATTERNS[0])
    assert pattern.search("$123.45")
    assert pattern.search("-฿5")
    assert not pattern.search("12 GPUs")


def test_storage_state_is_passed_as_path_without_cookie_reads():
    """Inspect code only; never open a storage-state file or inspect its values."""
    source = SCRIPT.read_text(encoding="utf-8")
    tree = ast.parse(source)
    functions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    storage = ast.get_source_segment(source, functions["check_storage_state"])
    context = ast.get_source_segment(source, functions["open_context"])
    assert storage and context
    assert "metadata ของไฟล์ (ไม่อ่านเนื้อหา)" in storage
    assert "read_text" not in storage and "json.load" not in storage and ".read_bytes(" not in storage
    assert 'kw["storage_state"] = str(storage_state)' in context
    assert "STATE_SENTINEL" not in storage and "cookies" not in storage


def test_help_is_available():
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, check=False)
    assert result.returncode == 0
    assert "--selftest" in result.stdout


def _browser_ready():
    try:
        pw = vc._import_playwright()
    except Exception as exc:  # selftest formats UsageError consistently
        return False, f"Playwright not installed: {exc}"
    try:
        with pw() as instance:
            browser = instance.chromium.launch(headless=True, args=list(vc.CHROMIUM_ARGS))
            browser.close()
    except Exception as exc:
        return False, f"Playwright Chromium unavailable: {exc}"
    return True, ""


@pytest.mark.skipif(not _browser_ready()[0], reason=_browser_ready()[1])
def test_selftest_passes_with_local_fixture():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--selftest"],
        capture_output=True,
        text=True,
        check=False,
        env=os.environ.copy(),
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "SELFTEST PASS" in result.stdout
