"""Regression checks for the compiled Tailwind/DaisyUI theme and UI contrast."""
from __future__ import annotations

import math
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "src" / "ui" / "static" / "styles"
TOKENS = STYLES / "tokens.css"
TAILWIND = STYLES / "tailwind.css"
CUSTOM = STYLES / "custom.css"
ACCESSIBILITY = STYLES / "accessibility.css"
INDEX = ROOT / "src" / "ui" / "index.html"
THEME_MANAGER = ROOT / "src" / "ui" / "static" / "scripts" / "theme" / "manager.js"
THEME_SOURCE = STYLES / "economy" / "input.css"


def _property_values(css: str, name: str) -> list[str]:
    return [value.strip() for value in re.findall(
        rf"{re.escape(name)}\s*:\s*([^;}}]+)", css
    )]


def _last_property(css: str, name: str) -> str:
    values = _property_values(css, name)
    assert values, f"Missing CSS custom property: {name}"
    return values[-1]


def _compiled_theme_properties(css: str, theme: str) -> dict[str, str] | None:
    """Return DaisyUI variables from one compiled theme rule, if present.

    Tailwind/DaisyUI emits non-default themes into the generated stylesheet.
    Those declarations are scoped by ``[data-theme=...]`` and must not be
    mixed with declarations from another theme when checking contrast.
    """
    marker = re.compile(
        rf"\[data-theme\s*=\s*['\\\"]?{re.escape(theme)}['\\\"]?\s*\]"
    )
    candidates: list[dict[str, str]] = []
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if not marker.search(match.group(1)):
            continue
        properties = {
            name: value.strip()
            for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+)", match.group(2))
        }
        if "--color-base-100" in properties and "--color-success" in properties:
            candidates.append(properties)
    return candidates[-1] if candidates else None


def _hex_rgb(value: str) -> tuple[float, float, float]:
    value = value.strip()
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", value), f"Expected six-digit hex color, got {value!r}"
    value = value[1:]
    return tuple(int(value[index:index + 2], 16) / 255 for index in (0, 2, 4))


def _oklch_rgb(value: str) -> tuple[float, float, float]:
    match = re.fullmatch(r"oklch\(\s*([\d.]+)%?\s+([\d.]+)\s+([\d.]+)\s*\)", value.strip())
    assert match, f"Unsupported OKLCH color: {value!r}"
    lightness = float(match.group(1))
    if "%" not in value.split()[0]:
        lightness *= 100
    lightness /= 100
    chroma = float(match.group(2))
    hue = math.radians(float(match.group(3)))
    a = chroma * math.cos(hue)
    b = chroma * math.sin(hue)

    l_root = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_root = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_root = lightness - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_root ** 3, m_root ** 3, s_root ** 3
    linear = (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )

    def encode(channel: float) -> float:
        channel = min(1.0, max(0.0, channel))
        return 12.92 * channel if channel <= 0.0031308 else 1.055 * channel ** (1 / 2.4) - 0.055

    return tuple(encode(channel) for channel in linear)


def _rgb(value: str) -> tuple[float, float, float]:
    value = value.strip()
    if value.startswith("#"):
        return _hex_rgb(value)
    if value.startswith("oklch("):
        return _oklch_rgb(value)
    raise AssertionError(f"Unsupported color format in contrast audit: {value!r}")


def _relative_luminance(rgb: tuple[float, float, float]) -> float:
    def linearize(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = map(linearize, rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(foreground: str, background: str) -> float:
    first = _relative_luminance(_rgb(foreground))
    second = _relative_luminance(_rgb(background))
    lighter, darker = sorted((first, second), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _token_color(name: str) -> str:
    tokens = TOKENS.read_text(encoding="utf-8")
    value = _last_property(tokens, name)
    if value.startswith("var("):
        reference = re.fullmatch(r"var\((--saldo-[\w-]+)\)", value)
        assert reference, f"Unsupported token alias for {name}: {value}"
        value = _last_property(tokens, reference.group(1))
    return value


def test_form_placeholder_uses_the_audited_high_contrast_token() -> None:
    css = TOKENS.read_text(encoding="utf-8")
    assert _last_property(css, "--saldo-text-input-placeholder") == "var(--saldo-text-placeholder)"
    ratio = _contrast_ratio(
        _token_color("--saldo-text-input-placeholder"),
        _token_color("--saldo-surface-input"),
    )
    assert ratio >= 4.5, f"Form placeholder contrast is only {ratio:.2f}:1"
    assert 6.8 <= ratio <= 7.1  # Guard against an accidental token/palette drift.


def test_daisyui_semantic_foreground_pairs_meet_wcag_aa_for_normal_text() -> None:
    framework = TAILWIND.read_text(encoding="utf-8")
    overrides = TOKENS.read_text(encoding="utf-8")

    dark = _compiled_theme_properties(framework, "dark")
    assert dark is not None, "Compiled Tailwind CSS is missing the dark DaisyUI theme"
    # tokens.css is loaded after Tailwind and intentionally overrides the dark
    # success foreground. Resolve that override against the DARK success fill;
    # never pair it with the last (possibly light-theme) declaration in the file.
    dark["--color-success-content"] = _last_property(overrides, "--color-success-content")

    semantic_pairs = (
        ("base-content/base-100", "--color-base-content", "--color-base-100"),
        ("base-content/base-200", "--color-base-content", "--color-base-200"),
        ("base-content/base-300", "--color-base-content", "--color-base-300"),
        ("primary-content/primary", "--color-primary-content", "--color-primary"),
        ("secondary-content/secondary", "--color-secondary-content", "--color-secondary"),
        ("accent-content/accent", "--color-accent-content", "--color-accent"),
        ("neutral-content/neutral", "--color-neutral-content", "--color-neutral"),
        ("info-content/info", "--color-info-content", "--color-info"),
        ("success-content/success", "--color-success-content", "--color-success"),
        ("warning-content/warning", "--color-warning-content", "--color-warning"),
        ("error-content/error", "--color-error-content", "--color-error"),
    )

    def failures_for(properties: dict[str, str]) -> dict[str, float]:
        failures: dict[str, float] = {}
        for label, foreground, background in semantic_pairs:
            assert foreground in properties, f"Missing {foreground} for {label}"
            assert background in properties, f"Missing {background} for {label}"
            ratio = _contrast_ratio(properties[foreground], properties[background])
            if ratio < 4.5:
                failures[label] = round(ratio, 3)
        return failures

    dark_failures = failures_for(dark)
    assert not dark_failures, f"Dark DaisyUI contrast below 4.5:1: {dark_failures}"

    # A compiled light theme is expected to appear after `npm run build:css`.
    # If the checked-in CSS has not yet been rebuilt, light-theme.css is still
    # tested separately by test_light_theme_foundation.py.
    light = _compiled_theme_properties(framework, "light")
    if light is not None:
        light_failures = failures_for(light)
        assert not light_failures, f"Light DaisyUI contrast below 4.5:1: {light_failures}"


def test_success_content_override_fixes_generated_daisyui_pair() -> None:
    tokens = TOKENS.read_text(encoding="utf-8")
    framework = TAILWIND.read_text(encoding="utf-8")
    foreground = _last_property(tokens, "--color-success-content")
    dark = _compiled_theme_properties(framework, "dark")
    assert dark is not None, "Compiled Tailwind CSS is missing the dark DaisyUI theme"
    background = dark["--color-success"]

    assert foreground == "oklch(35% .077 168.94)"
    assert _contrast_ratio(foreground, background) >= 4.5

    light = _compiled_theme_properties(framework, "light")
    if light is not None:
        assert _contrast_ratio(
            light["--color-success-content"], light["--color-success"]
        ) >= 4.5


def test_dialog_form_and_secondary_copy_pairs_meet_wcag_aa() -> None:
    pairs = {
        "form label": ("--saldo-text-form-label", "--saldo-surface-input"),
        "input suffix": ("--saldo-text-input-suffix", "--saldo-surface-input"),
        "dialog description": ("--saldo-text-dialog-description", "--saldo-surface-dialog"),
        "export format metadata": ("--saldo-text-export-format-meta", "--saldo-surface-export-format"),
        "table date": ("--saldo-text-table-date", "--saldo-surface-panel"),
        "price line": ("--saldo-text-price-line", "--saldo-surface-panel"),
    }
    failures = {}
    for label, (foreground, background) in pairs.items():
        ratio = _contrast_ratio(_token_color(foreground), _token_color(background))
        if ratio < 4.5:
            failures[label] = ratio
    assert not failures, f"Component text contrast below 4.5:1: {failures}"


def test_compiled_tailwind_contains_the_daisyui_components_used_by_saldo() -> None:
    """Check generated DaisyUI selectors without relying on CSS comments."""
    framework = TAILWIND.read_text(encoding="utf-8")
    for selector in (".btn", ".input", ".select", ".table", ".modal", ".modal-box"):
        pattern = rf"(?<![A-Za-z0-9_-]){re.escape(selector)}(?=\s|\{{|:|,|\[|\.)"
        assert re.search(pattern, framework), f"Compiled DaisyUI selector missing: {selector}"


def test_dark_only_theme_configuration_is_consistent_across_layers() -> None:
    html = INDEX.read_text(encoding="utf-8")
    manager = THEME_MANAGER.read_text(encoding="utf-8")
    tokens = TOKENS.read_text(encoding="utf-8")
    theme_source = " ".join(THEME_SOURCE.read_text(encoding="utf-8").split())

    assert re.search(r'<html[^>]+data-theme="dark"', html)
    assert '<meta name="color-scheme" content="dark">' in html
    assert "SUPPORTED_THEMES = Object.freeze(['dark'])" in manager
    assert "themes: dark --default, light;" in theme_source
    assert 'name: "light";' in theme_source
    assert 'default: false;' in theme_source
    assert ":root[data-theme=\"dark\"]" in tokens
    # DaisyUI may emit CSS for a non-default light theme at build time. That
    # does not make it selectable: the document and ThemeManager remain dark-only.
    assert "[data-theme=light]" not in tokens


def test_runtime_stylesheet_order_keeps_tokens_after_framework_css() -> None:
    html = INDEX.read_text(encoding="utf-8")
    stylesheet_paths = re.findall(r'<link[^>]+href=["\']([^"\']+)["\']', html)
    expected = [
        "static/styles/tailwind.css",
        "static/styles/tokens.css",
        "static/styles/custom.css",
        "static/styles/accessibility.css",
    ]
    positions = [stylesheet_paths.index(item) for item in expected]
    assert positions == sorted(positions)
    for relative in expected:
        assert (ROOT / "src" / "ui" / relative).is_file(), f"Missing application stylesheet: {relative}"
