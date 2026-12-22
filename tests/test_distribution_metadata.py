"""Regression checks for release metadata and installable package contents."""
from __future__ import annotations

import fnmatch
import json
import re
import tomllib
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "ui"
STATIC = UI / "static"
PYPROJECT = ROOT / "pyproject.toml"


def _project_config() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


class _StylesheetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "link":
            return
        values = dict(attrs)
        if values.get("rel") == "stylesheet" and values.get("href"):
            self.hrefs.append(str(values["href"]))


def test_release_version_is_synchronized_across_python_npm_and_docs() -> None:
    version_source = (ROOT / "src" / "version.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', version_source, re.MULTILINE)
    assert match, "src/version.py must define __version__"
    version = match.group(1)

    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    project = _project_config()["project"]

    assert package["version"] == version
    assert lock["version"] == version
    assert lock["packages"][""]["version"] == version
    assert "version" in project["dynamic"]
    assert re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.MULTILINE)
    assert f"**Current version:** `{version}`" in readme


def test_python_distribution_declares_finance_core_packages_and_runtime_dependencies() -> None:
    config = _project_config()
    setuptools = config["tool"]["setuptools"]
    packages = set(setuptools["packages"])
    required_packages = {
        "axiomlite_economy.finance_core",
        "axiomlite_economy.finance_core.application",
        "axiomlite_economy.finance_core.infrastructure",
        "axiomlite_economy.finance_core.infrastructure.persistence",
        "axiomlite_economy.finance_core.infrastructure.pricing",
        "axiomlite_economy.finance_core.pricing",
    }
    assert required_packages <= packages

    dependencies = config["project"]["dependencies"]
    assert any(item.startswith("cryptography>=") for item in dependencies)
    assert "saldo" in config["project"]["gui-scripts"]
    assert "axiomlite-economy" in config["project"]["gui-scripts"]


def test_distribution_package_data_covers_all_runtime_ui_resources() -> None:
    patterns = _project_config()["tool"]["setuptools"]["package-data"]["axiomlite_economy"]
    candidates = [UI / "index.html"]
    candidates.extend(path for path in (STATIC / "scripts").rglob("*.js") if path.is_file())
    runtime_suffixes = {".css", ".map", ".woff2", ".eot", ".svg", ".ttf", ".woff"}
    candidates.extend(
        path for path in (STATIC / "styles").rglob("*")
        if path.is_file() and path.suffix.lower() in runtime_suffixes
    )

    uncovered = []
    for path in candidates:
        package_path = (Path("ui") / path.relative_to(UI)).as_posix()
        if not any(fnmatch.fnmatchcase(package_path, pattern) for pattern in patterns):
            uncovered.append(package_path)
    assert not uncovered, f"Runtime UI files omitted from package data: {uncovered}"


def test_index_links_only_to_existing_local_stylesheets() -> None:
    html = (UI / "index.html").read_text(encoding="utf-8")
    parser = _StylesheetParser()
    parser.feed(html)
    assert parser.hrefs
    missing = [relative for relative in parser.hrefs if not (UI / relative).is_file()]
    assert not missing, f"HTML references missing local stylesheets: {missing}"


def test_tailwind_source_paths_resolve_to_the_real_html_and_script_tree() -> None:
    source = (STATIC / "styles" / "economy" / "input.css").read_text(encoding="utf-8")
    html_source = (STATIC / "styles" / "economy" / "../../../index.html").resolve()
    scripts_root = (STATIC / "styles" / "economy" / "../../scripts").resolve()

    assert '@source "../../../index.html";' in source
    assert '@source "../../scripts/**/*.js";' in source
    assert html_source == (UI / "index.html").resolve()
    assert any(scripts_root.rglob("*.js")), "Tailwind source glob must resolve to JavaScript modules"
