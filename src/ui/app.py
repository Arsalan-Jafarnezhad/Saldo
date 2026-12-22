"""PyWebView desktop application entry point."""

from __future__ import annotations

import logging
from pathlib import Path

from ..backend.api import EconomyAPI
from ..version import __version__
from config.paths import ICON_PATH
from config.runtime import default_desktop_runtime_config
from .runtime import DesktopRuntime

UI_DIR = Path(__file__).resolve().parent
INDEX_PATH = UI_DIR / "index.html"


def main() -> None:
    """Compose and start the native desktop application."""
    import webview

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    runtime = DesktopRuntime(
        webview=webview,
        api=EconomyAPI(),
        config=default_desktop_runtime_config(__version__),
        window_url=INDEX_PATH,
        icon_path=ICON_PATH,
    )
    runtime.run()


if __name__ == "__main__":
    main()
