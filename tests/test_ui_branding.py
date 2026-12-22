from pathlib import Path

from config.app import PRODUCT_NAME
from src.backend.api import EconomyAPI


def test_html_uses_runtime_product_name_placeholders():
    html_path = Path(__file__).parents[1] / "src" / "ui" / "index.html"
    html = html_path.read_text(encoding="utf-8")

    assert "data-product-name" in html
    assert "static/scripts/api/client.js" in html
    assert "static/scripts/components/toast.js" in html
    assert html.index("static/scripts/api/client.js") < html.index("static/scripts/economy/app.js")
    assert "AxiomLite Economy</title>" not in html


def test_backend_state_exposes_canonical_product_name(tmp_path, monkeypatch):
    from src import core
    from tests.conftest import TEST_SETTINGS, FakePriceService

    monkeypatch.setattr(core, "PriceService", FakePriceService)
    monkeypatch.setattr(core, "load_settings", lambda: dict(TEST_SETTINGS))
    api = EconomyAPI(year="2026", db_path=tmp_path / "branding.sqlite3")
    try:
        result = api.get_state("2026")
        assert result["ok"] is True
        assert result["data"]["app"]["name"] == PRODUCT_NAME
    finally:
        api._shutdown()
        api.economy.db.close()


def test_pywebview_transport_is_isolated_from_page_controller():
    ui_root = Path(__file__).parents[1] / "src" / "ui" / "static" / "scripts"
    page_controller = (ui_root / "economy" / "app.js").read_text(encoding="utf-8")
    api_client = (ui_root / "api" / "client.js").read_text(encoding="utf-8")

    assert "window.pywebview" not in page_controller
    assert "window.pywebview" in api_client
