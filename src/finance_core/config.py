"""Compatibility exports for domain modules.

Application-wide filesystem configuration lives in the top-level ``config/``
package. Keeping these re-exports avoids scattering path changes through the
finance engine.
"""

from config.paths import (  # noqa: F401
    ASSETS_DIR,
    BASE_IRT_AMOUNT,
    BASE_USD_AMOUNT,
    BASE_USDT_AMOUNT,
    DATA_DIR,
    DB_PATH,
    ICON_PATH,
    IMAGES_DIR,
    PRICE_CACHE_PATH,
    REPO_ROOT,
    resource_path,
)
