import re

import src
from src.version import __version__


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_current_version_is_1_1_0():
    assert __version__ == "1.1.0"


def test_package_exposes_same_version():
    assert src.__version__ == __version__
