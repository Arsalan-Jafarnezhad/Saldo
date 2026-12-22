"""Typed desktop-runtime configuration.

This module contains immutable launch-time settings only. Mutable user
preferences and financial values belong in the finance settings store.
"""

from __future__ import annotations

from dataclasses import dataclass

from .app import (
    DEBUG,
    PRODUCT_NAME,
    WINDOW_HEIGHT,
    WINDOW_MIN_HEIGHT,
    WINDOW_MIN_WIDTH,
    WINDOW_WIDTH,
)


@dataclass(frozen=True, slots=True)
class DesktopRuntimeConfig:
    """Validated settings required to create and run the desktop window."""

    product_name: str
    app_version: str
    debug: bool = DEBUG
    window_width: int = WINDOW_WIDTH
    window_height: int = WINDOW_HEIGHT
    minimum_width: int = WINDOW_MIN_WIDTH
    minimum_height: int = WINDOW_MIN_HEIGHT
    background_color: str = "#090d18"
    text_select: bool = True
    confirm_close: bool = False

    def __post_init__(self) -> None:
        if not self.product_name.strip():
            raise ValueError("product_name must not be empty")
        if not self.app_version.strip():
            raise ValueError("app_version must not be empty")
        dimensions = {
            "window_width": self.window_width,
            "window_height": self.window_height,
            "minimum_width": self.minimum_width,
            "minimum_height": self.minimum_height,
        }
        for name, value in dimensions.items():
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.minimum_width > self.window_width:
            raise ValueError("minimum_width cannot exceed window_width")
        if self.minimum_height > self.window_height:
            raise ValueError("minimum_height cannot exceed window_height")
        if not isinstance(self.debug, bool):
            raise ValueError("debug must be a boolean")
        if not isinstance(self.background_color, str) or not self.background_color.strip():
            raise ValueError("background_color must be a non-empty string")

    @property
    def window_title(self) -> str:
        """Return the visible window title from the canonical brand and version."""
        return f"{self.product_name} v{self.app_version}"


def default_desktop_runtime_config(app_version: str) -> DesktopRuntimeConfig:
    """Build the default desktop configuration from the canonical app config."""
    return DesktopRuntimeConfig(
        product_name=PRODUCT_NAME,
        app_version=app_version,
    )
