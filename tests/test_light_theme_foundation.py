"""Regression tests for the staged (not selectable) Saldo Light Theme."""
from __future__ import annotations

import math
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "src" / "ui" / "static" / "styles"
TOKENS = STYLES / "tokens.css"
LIGHT = STYLES / "light-theme.css"
INPUT = STYLES / "economy" / "input.css"
INDEX = ROOT / "src" / "ui" / "index.html"
MANAGER = ROOT / "src" / "ui" / "static" / "scripts" / "theme" / "manager.js"


def _properties(css: str) -> dict[str, str]:
    return {name: value.strip() for name, value in re.findall(
        r"(--[\w-]+)\s*:\s*([^;{}]+)", css
    )}


def _rgb(value: str) -> tuple[float, float, float]:
    value = value.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raw = value[1:]
        return tuple(int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4))
    match = re.fullmatch(r"oklch\(\s*([\d.]+)%\s+([\d.]+)\s+([\d.]+)\s*\)", value)
    assert match, f"Unsupported color value in contrast test: {value!r}"
    lightness, chroma, hue = map(float, match.groups())
    lightness /= 100
    hue = math.radians(hue)
    a, b = chroma * math.cos(hue), chroma * math.sin(hue)
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    linear = (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )
    def encode(channel: float) -> float:
        channel = min(1.0, max(0.0, channel))
        return 12.92 * channel if channel <= 0.0031308 else 1.055 * channel ** (1 / 2.4) - 0.055
    return tuple(encode(channel) for channel in linear)


def _resolve_color(properties: dict[str, str], name: str) -> str:
    value = properties[name]
    match = re.fullmatch(r"var\((--[\w-]+)\)", value)
    if match:
        return properties[match.group(1)]
    return value


def _luminance(value: str) -> float:
    rgb = _rgb(value)
    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
    red, green, blue = map(linear, rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def test_light_palette_covers_every_application_color_token() -> None:
    dark = _properties(TOKENS.read_text(encoding="utf-8"))
    light = _properties(LIGHT.read_text(encoding="utf-8"))
    color_tokens = {
        name for name, value in dark.items()
        if name.startswith("--saldo-")
        and (value.startswith("#") or value.startswith("rgba(") or value.startswith("var(") or value.startswith("oklch("))
        and not name.startswith("--saldo-print-")
    }
    missing = sorted(color_tokens - light.keys())
    assert not missing, f"Light theme is missing application color tokens: {missing}"
    assert len(color_tokens) >= 130, "Unexpectedly small color-token audit set"


def test_light_theme_defines_all_daisyui_semantic_variables() -> None:
    light = _properties(LIGHT.read_text(encoding="utf-8"))
    names = (
        "base-100", "base-200", "base-300", "base-content",
        "primary", "primary-content", "secondary", "secondary-content",
        "accent", "accent-content", "neutral", "neutral-content",
        "info", "info-content", "success", "success-content",
        "warning", "warning-content", "error", "error-content",
    )
    missing = [f"--color-{name}" for name in names if f"--color-{name}" not in light]
    assert not missing, f"Missing DaisyUI light-theme variables: {missing}"


def test_light_theme_text_and_daisyui_pairs_meet_wcag_aa() -> None:
    light = _properties(LIGHT.read_text(encoding="utf-8"))
    pairs = {
        "primary/canvas": ("--saldo-text-primary", "--saldo-surface-canvas"),
        "secondary/panel": ("--saldo-text-secondary", "--saldo-surface-panel"),
        "caption/panel": ("--saldo-text-caption", "--saldo-surface-panel"),
        "sidebar section/sidebar": ("--saldo-text-sidebar-section", "--saldo-surface-sidebar"),
        "sidebar footer/sidebar": ("--saldo-text-sidebar-footer", "--saldo-surface-sidebar"),
        "table cell/panel": ("--saldo-text-table-cell", "--saldo-surface-panel"),
        "table date/panel": ("--saldo-text-table-date", "--saldo-surface-panel"),
        "form label/input": ("--saldo-text-form-label", "--saldo-surface-input"),
        "placeholder/input": ("--saldo-text-input-placeholder", "--saldo-surface-input"),
        "dialog description/dialog": ("--saldo-text-dialog-description", "--saldo-surface-dialog"),
        "export metadata/surface": ("--saldo-text-export-format-meta", "--saldo-surface-export-format"),
        "price line/panel": ("--saldo-text-price-line", "--saldo-surface-panel"),
        "operation success/panel": ("--saldo-text-operation-success", "--saldo-surface-panel"),
        "operation warning/panel": ("--saldo-text-operation-warning", "--saldo-surface-panel"),
        "operation error/panel": ("--saldo-text-operation-error", "--saldo-surface-panel"),
    }
    failures = {}
    for label, (foreground, background) in pairs.items():
        ratio = _contrast(_resolve_color(light, foreground), _resolve_color(light, background))
        if ratio < 4.5:
            failures[label] = round(ratio, 3)
    assert not failures, f"Light semantic text contrast below 4.5:1: {failures}"

    daisy_pairs = (
        ("--color-base-content", "--color-base-100"),
        ("--color-base-content", "--color-base-200"),
        ("--color-base-content", "--color-base-300"),
        ("--color-primary-content", "--color-primary"),
        ("--color-secondary-content", "--color-secondary"),
        ("--color-accent-content", "--color-accent"),
        ("--color-neutral-content", "--color-neutral"),
        ("--color-info-content", "--color-info"),
        ("--color-success-content", "--color-success"),
        ("--color-warning-content", "--color-warning"),
        ("--color-error-content", "--color-error"),
    )
    failures = {}
    for foreground, background in daisy_pairs:
        ratio = _contrast(_resolve_color(light, foreground), _resolve_color(light, background))
        if ratio < 4.5:
            failures[f"{foreground}/{background}"] = round(ratio, 3)
    assert not failures, f"DaisyUI light theme contrast below 4.5:1: {failures}"


def test_light_theme_is_prepared_but_not_selectable_or_default() -> None:
    html = INDEX.read_text(encoding="utf-8")
    manager = MANAGER.read_text(encoding="utf-8")
    source = " ".join(INPUT.read_text(encoding="utf-8").split())
    assert '<html lang="en" data-theme="dark">' in html
    assert '<meta name="color-scheme" content="dark">' in html
    assert "SUPPORTED_THEMES = Object.freeze(['dark'])" in manager
    assert "themes: dark --default, light;" in source
    assert 'name: "light";' in source
    assert 'default: false;' in source
    assert 'color-scheme: light;' in source

    # A non-default DaisyUI theme is compiled into CSS at build time. Its
    # presence does not enable it in the application: only ThemeManager and
    # the document's data-theme decide which theme the user can select.
    assert 'data-theme="light"' not in html
    assert "SUPPORTED_THEMES = Object.freeze(['light'])" not in manager


def test_light_stylesheet_loads_after_application_styles_and_is_scoped() -> None:
    html = INDEX.read_text(encoding="utf-8")
    light = LIGHT.read_text(encoding="utf-8")
    paths = re.findall(r'<link[^>]+href=["\']([^"\']+)["\']', html)
    expected = [
        "static/styles/tailwind.css",
        "static/styles/tokens.css",
        "static/styles/custom.css",
        "static/styles/light-theme.css",
        "static/styles/accessibility.css",
    ]
    positions = [paths.index(item) for item in expected]
    assert positions == sorted(positions)
    assert (ROOT / "src/ui/static/styles/light-theme.css").is_file()
    assert ':root[data-theme="light"] {' in light
    assert ':root {' not in light, "Light palette must not affect the default dark root"


def test_light_palette_keeps_non_color_geometry_tokens_inherited() -> None:
    light = LIGHT.read_text(encoding="utf-8")
    for token in (
        "--saldo-font-family", "--saldo-font-size-xs", "--saldo-line-height-normal",
        "--saldo-space-1", "--saldo-space-6", "--saldo-radius-sm", "--saldo-radius-xl",
        "--saldo-transition-fast", "--saldo-transition-normal",
    ):
        assert token not in light, f"Non-color token should inherit unchanged: {token}"
