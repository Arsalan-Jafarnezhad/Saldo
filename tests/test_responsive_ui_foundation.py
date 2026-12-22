"""Responsive shell and runtime theme-token regression tests."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "ui"
INDEX = UI / "index.html"
CUSTOM = UI / "static" / "styles" / "custom.css"
TOKENS = UI / "static" / "styles" / "tokens.css"
LIGHT = UI / "static" / "styles" / "light-theme.css"
ACCESSIBILITY = UI / "static" / "styles" / "accessibility.css"


class _QuickAddParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.button_attrs: dict[str, str | None] | None = None
        self.label_attrs: dict[str, str | None] | None = None
        self._inside_button = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "button" and values.get("id") == "quick-add-button":
            self.button_attrs = values
            self._inside_button = True
        elif self._inside_button and tag == "span" and "desktop-label" in (values.get("class") or "").split():
            self.label_attrs = values

    def handle_endtag(self, tag: str) -> None:
        if tag == "button" and self._inside_button:
            self._inside_button = False


def test_quick_add_label_is_compact_on_mobile_but_remains_accessible() -> None:
    parser = _QuickAddParser()
    parser.feed(INDEX.read_text(encoding="utf-8"))
    assert parser.button_attrs is not None
    assert parser.button_attrs.get("aria-label") == "New transaction"
    assert parser.label_attrs is not None

    css = CUSTOM.read_text(encoding="utf-8")
    mobile_rule = re.search(r"@media\s*\(max-width:\s*720px\)\s*\{([^{}]|\{[^{}]*\})*\}", css)
    assert mobile_rule and re.search(r"\.desktop-label\s*\{\s*display:\s*none", mobile_rule.group(0))


def test_extra_narrow_topbar_reduces_spacing_without_hiding_controls() -> None:
    css = CUSTOM.read_text(encoding="utf-8")
    compact_rule = re.search(r"@media\s*\(max-width:\s*360px\)\s*\{((?:[^{}]|\{[^{}]*\})*)\}", css)
    assert compact_rule, "A compact topbar rule is required for 320px viewports."
    body = compact_rule.group(1)
    assert ".topbar" in body and "padding-left: 10px" in body
    assert ".topbar-actions" in body and "gap: 6px" in body
    assert ".year-picker select" in body and "width: 52px" in body


def test_all_application_saldo_variable_references_are_defined() -> None:
    styles = (CUSTOM, TOKENS, LIGHT, ACCESSIBILITY, INDEX)
    combined = "\n".join(path.read_text(encoding="utf-8") for path in styles)
    references = set(re.findall(r"var\(\s*(--saldo-[\w-]+)", combined))
    definitions = set(re.findall(r"(--saldo-[\w-]+)\s*:", combined))
    missing = sorted(references - definitions)
    assert not missing, f"Undefined Saldo CSS custom properties: {missing}"


def test_light_palette_remains_scoped_and_runtime_remains_dark_only() -> None:
    html = INDEX.read_text(encoding="utf-8")
    light = LIGHT.read_text(encoding="utf-8")
    manager = (UI / "static" / "scripts" / "theme" / "manager.js").read_text(encoding="utf-8")
    assert '<html lang="en" data-theme="dark">' in html
    assert '<meta name="color-scheme" content="dark">' in html
    assert ':root[data-theme="light"] {' in light
    assert ':root {' not in light
    assert "SUPPORTED_THEMES = Object.freeze(['dark'])" in manager


def test_responsive_tables_scroll_inside_their_own_container() -> None:
    css = CUSTOM.read_text(encoding="utf-8")
    assert re.search(r"\.table-wrap\s*\{[^}]*width:\s*100%[^}]*overflow-x:\s*auto", css)
