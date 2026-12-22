from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = ROOT / "src" / "ui" / "static" / "styles"


def _rule(css: str, selector: str) -> str:
    pattern = re.compile(r"(?m)(?:^|})\s*" + re.escape(selector) + r"\s*\{([^{}]*)\}")
    match = pattern.search(css)
    assert match is not None, f"Missing CSS rule: {selector}"
    return match.group(1)


def test_form_table_export_dialog_and_toast_rules_are_tokenized() -> None:
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    literal = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba)\(")
    selectors = (
        ".data-table td", ".data-table .date-cell", ".description-cell",
        ".amount-cell.income", ".amount-cell.expense", ".type-pill.income",
        ".type-pill.expense", ".table-action", ".table-action:hover",
        ".search-box input", ".toolbar-filters .select",
        ".type-option", ".type-option:has(input:checked)",
        ".income-option:has(input:checked)", ".form-control .label-text",
        ".form-control .label-text b",
        ".form-control .input, .form-control .select",
        ".form-control .input:focus, .form-control .select:focus",
        ".form-control .input::placeholder", ".hint-card",
        ".hint-card h3", ".breakdown-row", ".breakdown-row strong",
        ".export-format", ".export-format:hover", ".operation-success",
        ".operation-warning", ".operation-error", ".operation-neutral",
        ".modal-box", ".modal-heading p", ".toast-message",
        ".toast-message .material-symbols-rounded",
        ".toast-error .material-symbols-rounded",
        ".toast-warning .material-symbols-rounded", ".loading-spinner",
    )
    for selector in selectors:
        body = _rule(css, selector)
        assert not literal.search(body), f"Color literal remains in {selector}: {body}"


def test_patch_14_tokens_are_defined_and_consumed() -> None:
    tokens = (STYLES / "tokens.css").read_text(encoding="utf-8")
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    names = (
        "icon-search", "surface-control", "border-control",
        "text-table-cell", "border-table-row", "text-table-date",
        "text-table-description", "text-amount-income", "text-amount-expense",
        "text-pill-income", "text-pill-expense", "icon-table-action",
        "text-table-action-hover", "surface-table-action-hover",
        "icon-form-section", "text-type-option", "surface-type-option-selected",
        "text-form-label", "border-input-control", "text-input-placeholder",
        "surface-hint-card-start", "text-breakdown-label",
        "text-breakdown-value", "text-export-format",
        "surface-export-format", "text-operation-success",
        "text-operation-warning", "text-operation-error",
        "text-operation-neutral", "border-dialog", "surface-dialog",
        "text-toast", "surface-toast", "icon-toast-success",
        "icon-toast-error", "icon-toast-warning", "border-spinner",
    )
    for name in names:
        variable = f"--saldo-{name}"
        assert re.search(re.escape(variable) + r"\s*:", tokens), f"Token undefined: {variable}"
        assert f"var({variable})" in css, f"Token unused: {variable}"


def test_dark_theme_values_for_new_tokens_match_previous_component_palette() -> None:
    tokens = (STYLES / "tokens.css").read_text(encoding="utf-8")
    expected = {
        "--saldo-icon-search": '#77879e',
        "--saldo-surface-control": '#0d1522',
        "--saldo-border-control": '#253349',
        "--saldo-text-table-cell": '#a9b6c8',
        "--saldo-border-table-row": 'rgba(39,53,74,.65)',
        "--saldo-text-table-date": '#8898af',
        "--saldo-text-table-description": '#d5deeb',
        "--saldo-text-amount-income": '#4bd19a',
        "--saldo-text-amount-expense": '#f17e87',
        "--saldo-text-pill-income": '#59d5a2',
        "--saldo-text-pill-expense": '#f18a91',
        "--saldo-icon-table-action": '#8598b4',
        "--saldo-text-table-action-hover": '#a9c9ff',
        "--saldo-surface-table-action-hover": 'rgba(87,149,255,.12)',
        "--saldo-text-table-empty": '#74839a',
        "--saldo-text-empty-state": '#8a99af',
        "--saldo-text-empty-state-heading": '#dce5f2',
        "--saldo-icon-form-section": '#6ea5ff',
        "--saldo-text-optional-label": '#8b9bb1',
        "--saldo-surface-optional-label": '#1c293a',
        "--saldo-border-type-option": '#27364b',
        "--saldo-text-type-option": '#aab7c9',
        "--saldo-border-type-option-selected": 'rgba(87,149,255,.55)',
        "--saldo-surface-type-option-selected": 'rgba(87,149,255,.08)',
        "--saldo-text-type-option-selected": '#dce9ff',
        "--saldo-border-income-option-selected": 'rgba(57,201,138,.45)',
        "--saldo-surface-income-option-selected": 'rgba(57,201,138,.06)',
        "--saldo-text-form-label": '#a4b1c4',
        "--saldo-text-required": '#f07d87',
        "--saldo-border-input-control": '#2a3a51',
        "--saldo-outline-input-focus": 'rgba(87,149,255,.12)',
        "--saldo-text-input-placeholder": 'var(--saldo-text-placeholder)',
        "--saldo-text-input-suffix": '#71829b',
        "--saldo-surface-hint-card-start": '#121f33',
        "--saldo-icon-hint-card": '#76a8ff',
        "--saldo-text-hint-card-heading": '#e1eaf6',
        "--saldo-text-person": '#d7e1ef',
        "--saldo-icon-person-avatar": '#9ec1ff',
        "--saldo-border-breakdown-row": 'rgba(39,53,74,.6)',
        "--saldo-text-breakdown-label": '#93a2b7',
        "--saldo-text-breakdown-value": '#dce5f1',
        "--saldo-border-breakdown-total": '#40516a',
        "--saldo-text-breakdown-total": '#8bb7ff',
        "--saldo-text-export-card-title": '#e5edf8',
        "--saldo-text-export-card-description": '#8796ac',
        "--saldo-text-supported-formats-title": '#a7b5c8',
        "--saldo-text-supported-formats": '#73839b',
        "--saldo-text-export-format": '#a7b6ca',
        "--saldo-surface-export-format": '#0d1624',
        "--saldo-border-export-format-hover": '#477ed0',
        "--saldo-surface-export-format-hover": '#13243a',
        "--saldo-icon-export-format": '#80aaff',
        "--saldo-text-export-format-title": '#d9e3f1',
        "--saldo-text-export-format-meta": '#71829b',
        "--saldo-text-operation-success": '#78dbb1',
        "--saldo-text-operation-warning": '#f1c67c',
        "--saldo-text-operation-error": '#ff9da3',
        "--saldo-text-operation-neutral": '#91a5c2',
        "--saldo-surface-operation-neutral": 'rgba(87,149,255,.1)',
        "--saldo-border-dialog": '#31425a',
        "--saldo-surface-dialog": '#121d2d',
        "--saldo-text-dialog-description": '#8494ab',
        "--saldo-text-toast": '#d9e4f3',
        "--saldo-surface-toast": '#172437',
        "--saldo-icon-toast-success": '#53d19e',
        "--saldo-icon-toast-error": '#fa858b',
        "--saldo-icon-toast-warning": '#e8bb65',
        "--saldo-shadow-toast": '0 12px 35px rgba(0,0,0,.3)',
        "--saldo-border-spinner": 'rgba(255,255,255,.28)',
    }
    for variable, value in expected.items():
        assert re.search(re.escape(variable) + r":\s*" + re.escape(value) + r"\s*;", tokens), variable


def test_custom_css_color_literal_count_drops_from_patch_13_baseline() -> None:
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    literal = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgb|rgba)\(")
    assert len(literal.findall(css)) < 60


def test_custom_css_references_only_defined_saldo_tokens() -> None:
    tokens = (STYLES / "tokens.css").read_text(encoding="utf-8")
    css = (STYLES / "custom.css").read_text(encoding="utf-8")
    defined = set(re.findall(r"(--saldo-[\w-]+)\s*:", tokens))
    referenced = set(re.findall(r"var\((--saldo-[\w-]+)", css))
    assert referenced <= defined, f"Undefined Saldo tokens: {sorted(referenced - defined)}"
