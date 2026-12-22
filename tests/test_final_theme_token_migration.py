from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "src" / "ui" / "static" / "styles"
CUSTOM_CSS = STYLES / "custom.css"
TOKENS_CSS = STYLES / "tokens.css"
INDEX_HTML = ROOT / "src" / "ui" / "index.html"
APP_JS = ROOT / "src" / "ui" / "static" / "scripts" / "economy" / "app.js"

COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\s*\(")


def _token_values() -> dict[str, str]:
    text = TOKENS_CSS.read_text(encoding="utf-8")
    return dict(
        re.findall(r"(--saldo-[\w-]+):\s*([^;]+);", text)
    )


def test_custom_css_has_no_remaining_raw_color_literals() -> None:
    css = CUSTOM_CSS.read_text(encoding="utf-8")
    assert COLOR_LITERAL.findall(css) == []


def test_patch_15_semantic_tokens_preserve_previous_dark_values() -> None:
    tokens = _token_values()
    expected = {
        "--saldo-surface-icon-positive": "rgba(57,201,138,.11)",
        "--saldo-surface-icon-negative": "rgba(241,115,123,.11)",
        "--saldo-text-metric-foot": "#728199",
        "--saldo-asset-usdt": "#52c7b0",
        "--saldo-surface-asset-usdt": "rgba(82,199,176,.12)",
        "--saldo-asset-gold": "#e8bb65",
        "--saldo-surface-asset-gold": "rgba(232,187,101,.12)",
        "--saldo-text-action-danger-hover": "#ff9399",
        "--saldo-text-data-tool-icon": "#83b1ff",
        "--saldo-icon-export": "#5dd6a4",
        "--saldo-surface-privacy-note": "rgba(87,149,255,.045)",
        "--saldo-icon-privacy-note": "#78aaff",
        "--saldo-text-privacy-note": "#8495ac",
        "--saldo-text-privacy-note-strong": "#c8d9f2",
        "--saldo-text-app-footer": "#5e6d83",
        "--saldo-text-app-footer-secondary": "#7186a5",
        "--saldo-icon-button": "#9cacbf",
        "--saldo-surface-icon-button": "#111a29",
        "--saldo-border-icon-button-hover": "#3d5d88",
        "--saldo-shadow-sidebar-drawer": "15px 0 45px rgba(0,0,0,.24)",
        "--saldo-surface-sidebar-backdrop": "rgba(0,0,0,.54)",
        "--saldo-text-sidebar-footer-primary": "#91a1b8",
        "--saldo-text-sidebar-footer-secondary": "#a8b8cf",
        "--saldo-print-border": "#ddd",
        "--saldo-print-surface": "#fff",
        "--saldo-print-surface-muted": "#f5f5f5",
        "--saldo-print-text": "#111",
    }
    for name, value in expected.items():
        assert tokens.get(name) == value, f"Unexpected or missing value for {name}"


def test_custom_css_consumes_the_new_semantic_roles() -> None:
    css = CUSTOM_CSS.read_text(encoding="utf-8")
    roles = (
        "surface-icon-positive", "surface-icon-negative", "text-metric-foot",
        "asset-usdt", "surface-asset-usdt", "asset-gold", "surface-asset-gold",
        "text-action-danger-hover", "text-data-tool-icon", "icon-export",
        "surface-privacy-note", "icon-privacy-note", "text-privacy-note",
        "text-privacy-note-strong", "text-app-footer",
        "text-app-footer-secondary", "icon-button", "surface-icon-button",
        "border-icon-button-hover", "shadow-sidebar-drawer",
        "surface-sidebar-backdrop", "text-sidebar-footer-primary",
        "text-sidebar-footer-secondary",
    )
    tokens = _token_values()
    for role in roles:
        name = f"--saldo-{role}"
        assert name in tokens, f"Missing token definition: {name}"
        assert f"var({name})" in css, f"Token is defined but unused: {name}"


def test_custom_css_references_only_defined_saldo_tokens() -> None:
    css = CUSTOM_CSS.read_text(encoding="utf-8")
    defined = set(_token_values())
    referenced = set(re.findall(r"var\((--saldo-[\w-]+)", css))
    assert referenced <= defined, f"Undefined tokens: {sorted(referenced - defined)}"


def test_embedded_styles_use_tokens_and_keep_print_palette_scoped() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    style_match = re.search(r"<style>(.*?)</style>", html, flags=re.DOTALL)
    assert style_match is not None
    embedded_css = style_match.group(1)

    # The embedded stylesheet may contain selectors, but no raw color values.
    assert COLOR_LITERAL.findall(embedded_css) == []
    assert "var(--saldo-border-control)" in embedded_css
    assert "var(--saldo-print-border)" in embedded_css
    assert "var(--saldo-print-surface)" in embedded_css
    assert "var(--saldo-print-surface-muted)" in embedded_css
    assert "var(--saldo-print-text)" in embedded_css

    tokens_text = TOKENS_CSS.read_text(encoding="utf-8")
    print_block = re.search(r"@media\s+print\s*\{\s*:root\s*\{(.*?)\}\s*\}", tokens_text, re.DOTALL)
    assert print_block is not None, "Print palette must be scoped to print media"
    for name in (
        "--saldo-print-border", "--saldo-print-surface",
        "--saldo-print-surface-muted", "--saldo-print-text",
    ):
        assert name in print_block.group(1)


def test_user_configurable_contact_color_defaults_are_unchanged() -> None:
    html = INDEX_HTML.read_text(encoding="utf-8")
    js = APP_JS.read_text(encoding="utf-8")
    for color in ("#60a5fa", "#c084fc", "#fbbf24"):
        assert html.count(f'value="{color}"') == 1
        assert js.count(f"'{color}'") == 1
