"""Backward-compatible alias for :mod:`src.finance_core.price_service`.

The implementation lives in ``src.finance_core``. This module alias keeps
legacy imports working and, importantly, preserves module identity for code
that patches module-level collaborators in tests or integrations.
"""

import sys

from .finance_core import price_service as _implementation

sys.modules[__name__] = _implementation
