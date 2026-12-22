"""Desktop runtime composition and deterministic lifecycle management.

The module deliberately receives a PyWebView-compatible object instead of
importing ``webview``. This keeps runtime lifecycle tests headless and makes
PyWebView an outer adapter rather than a dependency of application services.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from config.runtime import DesktopRuntimeConfig


class DesktopRuntime:
    """Own the native window lifecycle and close the API exactly once."""

    def __init__(
        self,
        *,
        webview: Any,
        api: Any,
        config: DesktopRuntimeConfig,
        window_url: str | Path,
        icon_path: str | Path | None = None,
    ) -> None:
        self._webview = webview
        self._api = api
        self._config = config
        self._window_url = str(window_url)
        self._icon_path = Path(icon_path) if icon_path is not None else None
        self._window = None
        self._lock = threading.RLock()
        self._closed = False

    @property
    def window(self) -> Any | None:
        """Return the created native window, if any."""
        return self._window

    @property
    def closed(self) -> bool:
        """Whether the runtime has completed shutdown."""
        with self._lock:
            return self._closed

    def create_window(self) -> Any:
        """Create and attach the PyWebView window once."""
        with self._lock:
            if self._closed:
                raise RuntimeError("The desktop runtime is already closed.")
            if self._window is not None:
                return self._window

            icon = (
                str(self._icon_path)
                if self._icon_path is not None and self._icon_path.exists()
                else None
            )
            window = self._webview.create_window(
                title=self._config.window_title,
                url=self._window_url,
                js_api=self._api,
                width=self._config.window_width,
                height=self._config.window_height,
                min_size=(self._config.minimum_width, self._config.minimum_height),
                background_color=self._config.background_color,
                text_select=self._config.text_select,
                confirm_close=self._config.confirm_close,
            )
            self._window = window

            attach_window = getattr(self._api, "_attach_window", None)
            if callable(attach_window):
                attach_window(window)

            # PyWebView exposes an event object supporting ``+=`` registration.
            window.events.closed += self.shutdown
            return window

    def shutdown(self, *_args: Any, **_kwargs: Any) -> bool:
        """Close the API once; safe for both window events and ``finally``."""
        with self._lock:
            if self._closed:
                return False
            self._closed = True

        close = getattr(self._api, "close", None)
        if not callable(close):
            # Compatibility with older desktop bridges.
            close = getattr(self._api, "_shutdown", None)
        if callable(close):
            close()
        return True

    def run(self) -> None:
        """Create the window, enter the native event loop, and always shut down."""
        try:
            self.create_window()
            icon = (
                str(self._icon_path)
                if self._icon_path is not None and self._icon_path.exists()
                else None
            )
            self._webview.start(debug=self._config.debug, icon=icon)
        finally:
            self.shutdown()
