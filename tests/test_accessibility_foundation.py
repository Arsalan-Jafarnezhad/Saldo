from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tokens() -> dict[str, str]:
    source = (ROOT / "src/ui/static/styles/tokens.css").read_text(encoding="utf-8")
    return dict(re.findall(r"(--saldo-[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", source))


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color[index:index + 2], 16) / 255 for index in (1, 3, 5)]

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(first: str, second: str) -> float:
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_accessibility_stylesheet_loads_after_tokens_and_custom_css():
    html = (ROOT / "src/ui/index.html").read_text(encoding="utf-8")
    tokens = html.index('static/styles/tokens.css')
    custom = html.index('static/styles/custom.css')
    accessibility = html.index('static/styles/accessibility.css')
    assert tokens < custom < accessibility


def test_accessibility_stylesheet_is_included_in_source_tree():
    css = ROOT / "src/ui/static/styles/accessibility.css"
    assert css.is_file()
    assert css.stat().st_size > 500


def test_keyboard_focus_and_year_picker_outline_are_defined():
    css = (ROOT / "src/ui/static/styles/accessibility.css").read_text(encoding="utf-8")
    assert "):focus-visible" in css
    assert ".year-picker select:focus-visible" in css
    assert "outline-offset: var(--saldo-focus-outline-offset)" in css


def test_reduced_motion_and_forced_colors_preferences_are_respected():
    css = (ROOT / "src/ui/static/styles/accessibility.css").read_text(encoding="utf-8")
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "@media (forced-colors: active)" in css
    assert "outline-color: Highlight" in css


def test_supporting_text_and_focus_tokens_meet_selected_contrast_targets():
    tokens = _tokens()
    assert _contrast_ratio(tokens["--saldo-text-caption"], tokens["--saldo-surface-sidebar"]) >= 4.5
    assert _contrast_ratio(tokens["--saldo-text-caption"], tokens["--saldo-surface-panel"]) >= 4.5
    assert _contrast_ratio(tokens["--saldo-text-placeholder"], "#0b1421") >= 4.5
    assert _contrast_ratio(tokens["--saldo-focus-outline"], tokens["--saldo-surface-panel"]) >= 3.0


def test_theme_support_remains_dark_only():
    manager = (ROOT / "src/ui/static/scripts/theme/manager.js").read_text(encoding="utf-8")
    assert "Object.freeze(['dark'])" in manager
