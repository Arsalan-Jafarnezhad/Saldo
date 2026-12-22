# Saldo

**Current version:** `0.2.0`

A local-first personal finance desktop application built with **Python, PyWebView, HTML, Tailwind CSS, daisyUI, and vanilla JavaScript**.

The Python finance engine owns SQLite persistence, transaction validation, financial calculations, price services, and import/export. The desktop interface is a local HTML application that communicates with Python through a narrow PyWebView API adapter.

The Python distribution identifier remains `axiomlite-economy` for technical compatibility. The application brand and npm package name are **Saldo**.

## Requirements

- Python 3.11+.
- A supported PyWebView GUI backend (WebView2 on Windows; GTK or Qt on Linux; Cocoa on macOS).
- Node.js 20+ and npm are required only when rebuilding the frontend stylesheet.
- The checked-in `package-lock.json` pins the frontend build dependency graph.

## Run the desktop app

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements/base.txt
python main.py
```

PyWebView uses the system webview. On Windows, install the Microsoft Edge WebView2 Runtime if it is not already present.

## Frontend assets

The frontend uses plain HTML and modular vanilla JavaScript. It does not require React, Vue, or a runtime asset server.

- HTML entry point: `src/ui/index.html`.
- JavaScript modules: `src/ui/static/scripts/`.
- Custom styles: `src/ui/static/styles/custom.css`.
- Design tokens: `src/ui/static/styles/tokens.css`.
- Tailwind/daisyUI input: `src/ui/static/styles/economy/input.css`.
- Tailwind build output: `src/ui/static/styles/tailwind.css`.

Install the exact frontend dependencies and rebuild the stylesheet from the repository root:

```bash
npm ci
npm run build
```

Material Symbols and CoreUI styles/fonts are bundled locally. Saldo does not request external UI assets at runtime.

## Build and verify a distribution

The application version is defined in one Python source file (`src/version.py`). The npm manifest, lockfile, and Changelog are kept synchronized with it. UI version labels are populated at runtime from Python application state, and the Python distribution metadata reads this value dynamically.

```bash
python -m pip install -r requirements/dev.txt
python -m build
```

Inspect the resulting wheel before distributing it. It must contain `axiomlite_economy/finance_core/`, `axiomlite_economy/ui/index.html`, every JavaScript module, and the CSS/font/vendor assets under `axiomlite_economy/ui/static/`. For an installation check, install the wheel in a separate clean virtual environment and verify that `import axiomlite_economy.finance_core` succeeds before launching the `saldo` command.

## Project structure

```text
Saldo/
├── config/
│   ├── app.py                 # Application identity and window settings
│   ├── paths.py               # OS data paths and bundled resources
│   └── runtime.py             # Validated desktop-window configuration
├── src/
│   ├── backend/api.py         # PyWebView JavaScript/Python bridge
│   ├── finance_core/
│   │   ├── application/       # Use cases, ports, backup and restore
│   │   ├── infrastructure/    # SQLite repository and price adapters
│   │   ├── pricing/            # Price-domain contracts
│   │   └── *.py                # Finance engine modules
│   ├── ui/
│   │   ├── index.html
│   │   └── static/
│   │       ├── scripts/       # API, components, pages, state and theme
│   │       └── styles/        # Design tokens, themes, vendor and generated CSS
│   └── version.py             # Canonical application version
├── tests/
│   └── js/                    # Node.js frontend tests
├── main.py
├── package.json
├── package-lock.json
├── pyproject.toml
└── requirements/
    ├── base.txt
    └── dev.txt
```

## Backend/frontend boundary

The frontend only collects input and renders data. Python remains responsible for:

- validating amounts, dates, asset types, and quantities;
- all SQLite reads and writes;
- net-worth, cash-flow, monthly, and asset calculations;
- starting-balance settings;
- live/cached/fallback price handling;
- importing and exporting supported ledger formats.

`src/backend/api.py` is the only interface the browser layer should use for application operations. It returns JSON-safe dictionaries and delegates use cases to `src/finance_core/application/`. The finance core does not depend on PyWebView or browser APIs.

## Local data and privacy

There is intentionally no project-local data directory. At runtime, mutable data is stored in the current user's application-data directory. Its name deliberately remains `AxiomLite Economy` so existing installations keep using their current data after the display-brand change:

| Platform | Directory |
| --- | --- |
| Windows | `%APPDATA%/AxiomLite Economy/` |
| macOS | `~/Library/Application Support/AxiomLite Economy/` |
| Linux | `$XDG_DATA_HOME/AxiomLite Economy/` or `~/.local/share/AxiomLite Economy/` |

The directory contains the SQLite database, settings, and price-cache files. Those user files are not included in source or distribution archives.

## Existing functionality

- Income and expense transactions with dates, contacts, and descriptions.
- Contact creation, renaming, deletion, and category preferences.
- USDT and 18K gold holding tracking.
- Net-worth and monthly cash-flow calculations.
- Background price refresh with cached/fallback status.
- Import: TXT, CSV, JSON, TOML, YAML, SQL, SQLite.
- Export: TXT, CSV, JSON, TOML, YAML, SQL.
- Integrity-checked backups, password-protected backup archives, and guarded restore/recovery.

## Architecture and future work

Python remains the authoritative application and finance layer. Selected computational hot spots may be implemented in Rust in the future, but only after profiling demonstrates a measurable benefit. Any Rust integration should sit behind a narrow, testable computation boundary; this is not a plan to rewrite the complete finance core.

The current engineering focus is distribution integrity, modular UI templates/styles, regression coverage, and a reliable desktop release process.
