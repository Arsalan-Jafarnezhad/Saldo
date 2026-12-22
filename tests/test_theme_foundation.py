from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_design_tokens_load_before_custom_styles():
    html = (ROOT / "src/ui/index.html").read_text(encoding="utf-8")
    tokens = html.index('static/styles/tokens.css')
    custom = html.index('static/styles/custom.css')
    assert tokens < custom


def test_theme_manager_loads_before_application_orchestrator():
    html = (ROOT / "src/ui/index.html").read_text(encoding="utf-8")
    manager = html.index('static/scripts/theme/manager.js')
    app = html.index('static/scripts/economy/app.js')
    assert manager < app


def test_theme_manager_is_initialized_by_application():
    app = (ROOT / "src/ui/static/scripts/economy/app.js").read_text(encoding="utf-8")
    assert "window.FinanceApp.theme.init();" in app


def test_tokens_define_core_semantic_roles_and_preserve_dark_values():
    tokens = (ROOT / "src/ui/static/styles/tokens.css").read_text(encoding="utf-8")
    required = [
        "--saldo-surface-canvas: #090d18",
        "--saldo-surface-sidebar: #0c1220",
        "--saldo-surface-panel: #101827",
        "--saldo-text-primary: #e7edf7",
        "--saldo-accent: #5795ff",
        "--saldo-success: #39c98a",
        "--saldo-danger: #f1737b",
        "--saldo-radius-md",
        "--saldo-shadow-panel",
    ]
    for token in required:
        assert token in tokens


def test_theme_manager_does_not_advertise_incomplete_light_theme():
    manager = (ROOT / "src/ui/static/scripts/theme/manager.js").read_text(encoding="utf-8")
    assert "Object.freeze(['dark'])" in manager
    assert "Unsupported theme" in manager
    assert 'data-theme="dark"' in (ROOT / "src/ui/index.html").read_text(encoding="utf-8")


def test_legacy_css_variables_are_aliases_to_semantic_tokens():
    css = (ROOT / "src/ui/static/styles/custom.css").read_text(encoding="utf-8")
    for declaration in (
        "--app-bg: var(--saldo-surface-canvas)",
        "--sidebar-bg: var(--saldo-surface-sidebar)",
        "--panel-bg: var(--saldo-surface-panel)",
        "--accent: var(--saldo-accent)",
        "--green: var(--saldo-success)",
    ):
        assert declaration in css
