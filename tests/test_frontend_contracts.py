"""Static contract checks between the page controller, components and bridge."""

import re
from pathlib import Path

from src.backend.api import EconomyAPI


ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / "src" / "ui" / "static" / "scripts"


def test_index_loads_foundation_scripts_before_page_controller():
    html = (ROOT / "src" / "ui" / "index.html").read_text(encoding="utf-8")
    paths = [
        "static/scripts/api/contracts.js",
        "static/scripts/api/client.js",
        "static/scripts/state/store.js",
        "static/scripts/components/toast.js",
        "static/scripts/components/dialog.js",
        "static/scripts/components/form.js",
        "static/scripts/pages/transactions.js",
        "static/scripts/pages/contacts.js",
        "static/scripts/economy/app.js",
    ]
    positions = [html.index(path) for path in paths]
    assert positions == sorted(positions)


def test_page_controller_uses_store_and_components_not_native_webview():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    assert "window.pywebview" not in controller
    assert "FinanceApp.state.createStore" in controller
    assert "FinanceApp.components.dialog" in controller
    assert "showModal()" not in controller
    assert "dialogs.close" in controller


def test_bridge_methods_called_by_frontend_exist_on_python_adapter():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    called = set(re.findall(r"callApi\(['\"]([a-z_]+)['\"]", controller))
    public_methods = {
        name for name, value in EconomyAPI.__dict__.items()
        if callable(value) and not name.startswith("_")
    }
    assert called
    assert called <= public_methods


def test_polling_timer_is_released_when_page_is_hidden_or_unloaded():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    assert "window.setInterval" in controller
    assert "window.clearInterval" in controller
    assert "pagehide" in controller
    assert "beforeunload" in controller


def test_dialog_component_uses_native_dialog_methods_without_business_logic():
    dialog = (SCRIPTS / "components" / "dialog.js").read_text(encoding="utf-8")
    assert "showModal" in dialog
    assert "dialog.close" in dialog
    assert "FinanceApp.api" not in dialog


def test_all_frontend_bridge_calls_have_explicit_contracts():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    contract_source = (SCRIPTS / "api" / "contracts.js").read_text(encoding="utf-8")
    called = set(re.findall(r"callApi\(['\"]([a-z_]+)['\"]", controller))
    declared = set(re.findall(r"^    ([a-z_]+): \{", contract_source, re.MULTILINE))
    public_methods = {
        name for name, value in EconomyAPI.__dict__.items()
        if callable(value) and not name.startswith("_")
    }

    assert called
    assert called <= declared
    assert declared <= public_methods


def test_form_component_is_loaded_and_used_by_page_controller():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    component = (SCRIPTS / "components" / "form.js").read_text(encoding="utf-8")
    assert "FinanceApp.components.form" in controller
    assert "forms.validate($('#transaction-form'))" in controller
    assert "forms.validate($('#user-form'))" in controller
    assert "function setBusy" in component


def test_html_references_only_existing_frontend_scripts():
    html = (ROOT / "src" / "ui" / "index.html").read_text(encoding="utf-8")
    referenced = re.findall(r'<script\s+defer\s+src="([^"]+)"', html)
    assert referenced
    for relative in referenced:
        assert (ROOT / "src" / "ui" / relative).is_file(), relative


def test_page_rendering_and_filtering_are_owned_by_page_controllers():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    transactions = (SCRIPTS / "pages" / "transactions.js").read_text(encoding="utf-8")
    contacts = (SCRIPTS / "pages" / "contacts.js").read_text(encoding="utf-8")

    assert "pages.transactions.createController" in controller
    assert "pages.contacts.createController" in controller
    assert "function getFilteredTransactions" not in controller
    assert "function renderUsers" not in controller
    assert "function renderUserSelect" not in controller
    assert "filterTransactions" in transactions
    assert "filterContacts" in contacts


def test_page_controller_scripts_load_before_the_application_orchestrator():
    html = (ROOT / "src" / "ui" / "index.html").read_text(encoding="utf-8")
    transaction_position = html.index("static/scripts/pages/transactions.js")
    contacts_position = html.index("static/scripts/pages/contacts.js")
    app_position = html.index("static/scripts/economy/app.js")
    assert transaction_position < app_position
    assert contacts_position < app_position



def test_backup_action_is_declared_in_frontend_and_backend_contracts():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    contract_source = (SCRIPTS / "api" / "contracts.js").read_text(encoding="utf-8")
    html = (ROOT / "src" / "ui" / "index.html").read_text(encoding="utf-8")
    assert "callApi('backup_encrypted_database', password)" in controller
    assert "backup_encrypted_database: {" in contract_source
    assert 'id="backup-button"' in html
    assert 'id="backup-result"' in html
    assert 'id="backup-password-form"' in html
    assert 'id="backup-password-confirm"' in html
    assert "password-protected archive" in html
    assert "The archive is not encrypted" not in html


def test_restore_flow_is_explicitly_confirmed_and_uses_validated_bridge_contracts():
    controller = (SCRIPTS / "economy" / "app.js").read_text(encoding="utf-8")
    contract_source = (SCRIPTS / "api" / "contracts.js").read_text(encoding="utf-8")
    html = (ROOT / "src" / "ui" / "index.html").read_text(encoding="utf-8")

    assert "callApi('inspect_backup')" in controller
    assert "callApi('restore_backup', pending.restore_id)" in controller
    assert "isRestoreToken" in contract_source
    assert "cancel_restore_preview: {" in contract_source
    assert 'id="restore-password-form"' in html
    assert 'id="restore-button"' in html
    assert 'id="restore-dialog"' in html
    assert 'id="restore-confirm-button"' in html
    assert 'id="restore-cancel-button"' in html
    assert "emergency recovery snapshot" in html
