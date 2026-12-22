"""Headless tests for desktop composition and deterministic shutdown."""

from pathlib import Path

import pytest

from config.app import PRODUCT_NAME
from config.runtime import DesktopRuntimeConfig, default_desktop_runtime_config
from src.ui.runtime import DesktopRuntime


class FakeEvent:
    def __init__(self):
        self.callbacks = []

    def __iadd__(self, callback):
        self.callbacks.append(callback)
        return self

    def fire(self):
        for callback in list(self.callbacks):
            callback()


class FakeWindow:
    def __init__(self):
        self.events = type("Events", (), {})()
        self.events.closed = FakeEvent()


class FakeAPI:
    def __init__(self):
        self.attached_window = None
        self.close_calls = 0

    def _attach_window(self, window):
        self.attached_window = window

    def close(self):
        self.close_calls += 1


class FakeWebView:
    def __init__(self, *, start_error=None, fire_close=False):
        self.created = []
        self.start_calls = []
        self.start_error = start_error
        self.fire_close = fire_close

    def create_window(self, **kwargs):
        window = FakeWindow()
        self.created.append((window, kwargs))
        return window

    def start(self, **kwargs):
        self.start_calls.append(kwargs)
        if self.fire_close:
            self.created[0][0].events.closed.fire()
        if self.start_error:
            raise self.start_error


def make_config(**overrides):
    values = {
        "product_name": PRODUCT_NAME,
        "app_version": "1.1.0",
    }
    values.update(overrides)
    return DesktopRuntimeConfig(**values)


def test_runtime_config_derives_window_title_from_brand_and_version():
    config = default_desktop_runtime_config("2.0.0")
    assert config.window_title == f"{PRODUCT_NAME} v2.0.0"


def test_runtime_config_rejects_invalid_dimensions():
    with pytest.raises(ValueError, match="positive integer"):
        make_config(window_width=0)
    with pytest.raises(ValueError, match="cannot exceed"):
        make_config(minimum_width=2000)


def test_runtime_creates_window_once_and_shutdown_is_idempotent(tmp_path):
    webview = FakeWebView()
    api = FakeAPI()
    runtime = DesktopRuntime(
        webview=webview,
        api=api,
        config=make_config(),
        window_url=tmp_path / "index.html",
    )

    first = runtime.create_window()
    second = runtime.create_window()

    assert first is second
    assert len(webview.created) == 1
    assert api.attached_window is first
    assert webview.created[0][1]["title"] == "Saldo v1.1.0"

    first.events.closed.fire()
    assert runtime.closed is True
    assert api.close_calls == 1
    assert runtime.shutdown() is False
    assert api.close_calls == 1

    with pytest.raises(RuntimeError, match="already closed"):
        runtime.create_window()


def test_runtime_always_closes_api_when_native_event_loop_fails(tmp_path):
    webview = FakeWebView(start_error=RuntimeError("native loop failed"))
    api = FakeAPI()
    runtime = DesktopRuntime(
        webview=webview,
        api=api,
        config=make_config(),
        window_url=tmp_path / "index.html",
    )

    with pytest.raises(RuntimeError, match="native loop failed"):
        runtime.run()

    assert runtime.closed is True
    assert api.close_calls == 1


def test_runtime_finally_and_closed_event_do_not_double_close_api(tmp_path):
    webview = FakeWebView(fire_close=True)
    api = FakeAPI()
    runtime = DesktopRuntime(
        webview=webview,
        api=api,
        config=make_config(),
        window_url=tmp_path / "index.html",
    )

    runtime.run()

    assert runtime.closed is True
    assert api.close_calls == 1
    assert webview.start_calls == [{"debug": False, "icon": None}]


def test_desktop_runtime_module_does_not_import_pywebview():
    source = Path(__file__).parents[1] / "src" / "ui" / "runtime.py"
    text = source.read_text(encoding="utf-8")
    assert "import webview" not in text
    assert "from webview" not in text
