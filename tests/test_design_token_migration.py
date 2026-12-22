from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "src" / "ui" / "static" / "styles"


def _css_rule(css: str, selector: str) -> str:
    pattern = re.compile(r"(?m)(?:^|\})\s*" + re.escape(selector) + r"\s*\{([^{}]*)\}")
    match = pattern.search(css)
    assert match is not None, f"CSS rule not found: {selector}"
    return match.group(1)


def _relative_luminance(color: str) -> float:
    value = color.lstrip("#")
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4 for channel in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(foreground: str, background: str) -> float:
    first = _relative_luminance(foreground)
    second = _relative_luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


def test_app_shell_and_dashboard_rules_use_tokens_not_raw_colors() -> None:
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    selectors = (
        ".brand-mark",
        ".brand-copy span",
        ".sidebar-caption",
        ".nav-item",
        ".nav-item > .material-symbols-rounded",
        ".nav-item:hover",
        ".nav-item.active",
        ".nav-count",
        ".sidebar-status",
        ".status-dot",
        ".status-warning",
        ".social-links a",
        ".social-links a:hover",
        ".topbar",
        ".breadcrumb",
        ".breadcrumb .material-symbols-rounded",
        ".breadcrumb strong",
        ".year-picker",
        ".year-picker select",
        ".page-heading h1",
        ".eyebrow",
        ".price-status",
        ".metric-card",
        ".metric-primary",
        ".metric-top",
        ".metric-icon",
        ".metric-value",
        ".panel-heading h2, .form-section-title h2",
        ".panel-heading p, .form-section-title p",
        ".panel-heading-icon",
        ".chart-y-tick",
        ".chart-plot",
        ".chart-grid-line",
        ".chart-month-label",
        ".chart-legend",
        ".holding-identity strong, .holding-value strong",
        ".holding-identity small, .holding-value small",
    )
    literal_color = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba)\(")
    for selector in selectors:
        body = _css_rule(css, selector)
        assert not literal_color.search(body), f"Raw color literal remains in {selector}: {body}"


def test_migrated_role_tokens_are_defined_and_used() -> None:
    tokens = (STYLES / "tokens.css").read_text(encoding="utf-8")
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    roles = (
        "brand-mark-start", "brand-mark-end", "brand-mark-shadow",
        "text-navigation-hover", "surface-navigation-hover",
        "text-navigation-active", "text-navigation-count", "surface-navigation-count",
        "border-sidebar-status", "surface-subtle-overlay", "indicator-neutral",
        "indicator-neutral-halo", "indicator-warning-halo", "surface-topbar",
        "text-breadcrumb", "icon-breadcrumb", "text-breadcrumb-current",
        "text-year-picker", "text-year-value", "text-eyebrow", "text-price-status",
        "surface-metric-start", "shadow-metric", "border-metric-primary",
        "surface-metric-primary-start", "surface-metric-primary-end",
        "text-metric-label", "icon-metric", "text-metric-value",
        "text-panel-heading", "text-panel-description", "icon-panel-heading",
        "text-chart-axis", "border-chart-baseline", "border-chart-gridline",
        "text-chart-month", "text-chart-legend", "text-holding-primary",
        "text-holding-secondary", "text-price-line", "text-price-value", "chart-usdt",
    )
    for role in roles:
        variable = f"--saldo-{role}"
        assert re.search(re.escape(variable) + r"\s*:", tokens), f"Token not defined: {variable}"
        assert f"var({variable})" in css, f"Token is not consumed by custom.css: {variable}"


def test_remaining_custom_css_color_literal_count_is_below_baseline() -> None:
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    literal_color = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba)\(")
    # Patch 12 baseline: 168 color literals in custom.css. This tranche must
    # keep the count below 100 while preserving the deliberately deferred areas.
    assert len(literal_color.findall(css)) < 100


def test_selected_small_text_roles_meet_wcag_aa_on_dark_surfaces() -> None:
    tokens = (STYLES / "tokens.css").read_text(encoding="utf-8")
    values = dict(re.findall(r"(--saldo-[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", tokens))
    pairs = (
        ("--saldo-text-secondary", "--saldo-surface-sidebar"),
        ("--saldo-text-price-status", "--saldo-surface-panel"),
        ("--saldo-text-panel-description", "--saldo-surface-panel"),
        ("--saldo-text-chart-axis", "--saldo-surface-panel"),
        ("--saldo-text-breadcrumb", "--saldo-surface-sidebar"),
    )
    for foreground, background in pairs:
        ratio = _contrast_ratio(values[foreground], values[background])
        assert ratio >= 4.5, f"{foreground} on {background} has contrast {ratio:.2f}:1"
