"""TC-075 (static part): the UI uses no HTML-injection sinks and nothing the CSP forbids.

The browser part of TC-075 (a label containing <script> renders as text) and the CSP
console check are recorded in docs/evidence/security.md.
"""

import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[2] / "src" / "web"
APP_JS = (WEB / "app.js").read_text(encoding="utf-8")
INDEX = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "app.css").read_text(encoding="utf-8")

JS_FORBIDDEN = {
    "innerHTML": r"\binnerHTML\b",
    "outerHTML": r"\bouterHTML\b",
    "insertAdjacentHTML": r"\binsertAdjacentHTML\b",
    "document.write": r"\bdocument\.write(ln)?\b",
    "eval": r"\beval\s*\(",
    "new Function": r"\bnew\s+Function\b",
    "string timer": r"\bset(Timeout|Interval)\s*\(\s*['\"`]",
    "style attribute": r"setAttribute\(\s*['\"]style['\"]",
    "inline handler attribute": r"setAttribute\(\s*['\"]on[a-z]+['\"]",
    "javascript: URL": r"javascript:",
    "DOMParser": r"\bDOMParser\b",
    "createContextualFragment": r"\bcreateContextualFragment\b",
}


@pytest.mark.parametrize("name,pattern", JS_FORBIDDEN.items())
def test_app_js_has_no_forbidden_sink(name, pattern):
    hits = [i + 1 for i, line in enumerate(APP_JS.splitlines()) if re.search(pattern, line)]
    assert hits == [], f"{name} at app.js lines {hits}"


def test_index_has_only_external_scripts():
    scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", INDEX, flags=re.S | re.I)
    assert scripts, "expected the app.js script tag"
    assert all(body.strip() == "" for body in scripts), "inline script body found"
    for tag in re.findall(r"<script\b[^>]*>", INDEX, flags=re.I):
        assert re.search(r"\bsrc=\"/static/app\.js\"", tag)


def test_index_has_no_inline_style_or_handlers():
    assert not re.search(r"<style\b", INDEX, flags=re.I)
    assert not re.search(r"\sstyle\s*=", INDEX, flags=re.I)
    assert not re.search(r"\son[a-z]+\s*=", INDEX, flags=re.I)
    assert "javascript:" not in INDEX.lower()


def test_index_loads_only_same_origin_assets():
    urls = re.findall(r"\b(?:src|href)=\"([^\"]+)\"", INDEX)
    external = [u for u in urls if re.match(r"^(https?:)?//", u)]
    # Attribution links are anchors (navigation), not loaded resources.
    loaded = re.findall(r"<(?:script|link|img|iframe)\b[^>]*\b(?:src|href)=\"([^\"]+)\"", INDEX)
    # "data:," is the empty favicon (stops a /favicon.ico request); the CSP allows img data:.
    assert all(u.startswith("/static/") or u == "data:," for u in loaded), loaded
    assert all(re.search(r"<a\b[^>]*href=\"" + re.escape(u), INDEX) for u in external)


def test_css_imports_nothing_external():
    assert "@import" not in CSS
    assert not re.search(r"url\(\s*['\"]?(https?:)?//", CSS)
