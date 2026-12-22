from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_and_overview_modules_load_before_application_orchestrator():
    html = (ROOT / "src/ui/index.html").read_text(encoding="utf-8")
    expected = [
        'static/scripts/pages/transactions.js',
        'static/scripts/pages/contacts.js',
        'static/scripts/pages/dashboard.js',
        'static/scripts/pages/overview.js',
        'static/scripts/economy/app.js',
    ]
    positions = [html.index(script) for script in expected]
    assert positions == sorted(positions)


def test_application_orchestrator_delegates_dashboard_and_overview_rendering():
    app = (ROOT / "src/ui/static/scripts/economy/app.js").read_text(encoding="utf-8")
    assert "dashboardPage.renderDashboard(dashboard, overview, prices);" in app
    assert "overviewPage.renderOverview(overview, dashboard, prices);" in app
    assert "dashboardPage.renderChart(state.data.dashboard.monthly)" in app
    assert "function renderDashboard(" not in app
    assert "function renderOverview(" not in app
    assert "function renderChart(" not in app


def test_dashboard_and_overview_modules_are_present():
    scripts = ROOT / "src/ui/static/scripts/pages"
    assert (scripts / "dashboard.js").is_file()
    assert (scripts / "overview.js").is_file()
