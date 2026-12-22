# AxiomLite Economy

A local-first personal finance desktop application built with **Python, PyWebView, HTML, Tailwind CSS, daisyUI, and vanilla JavaScript**.

The original economy engine has been retained: SQLite persistence, income/expense tracking, saved counterparties, USDT and gold holdings, background price refresh, and ledger import/export are handled by Python. The desktop interface is a local HTML application that communicates with Python through the PyWebView JavaScript API.

> The archive's original filename was `economy analyzer.zip`; the actual project name is **AxiomLite Economy**.

## Requirements

- Python 3.11+
- A supported PyWebView GUI backend (WebView2 on Windows; GTK or Qt on Linux; Cocoa on macOS)
- Node.js and npm for building the frontend stylesheet
- Tailwind CSS and daisyUI installed/configured by the project owner
- CoreUI brand icons and Material Symbols Rounded imported by the project owner

## Run the desktop app

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python main.py
```

PyWebView uses the system webview. On Windows, install the Microsoft Edge WebView2 Runtime if it is not already present.

## Frontend assets

The frontend is intentionally dependency-light: it uses plain HTML and modular vanilla JavaScript. There is no React, Vue, or frontend bundler requirement.

- HTML entry point: `src/ui/templates/index.html`
- JavaScript: `src/ui/static/scripts/economy/app.js`
- Custom styles: `src/ui/static/styles/custom.css`
- Tailwind/daisyUI input: `src/ui/static/styles/economy/input.css`
- Tailwind build output: `src/ui/static/styles/tailwind.css`

The framework and icon imports have deliberately **not** been added. Wire your Tailwind CSS / daisyUI imports and plugin configuration in `input.css`, then build the stylesheet:

```bash
npm run build:css
```

Use the rounded Material Symbols family for the `material-symbols-rounded` class. CoreUI is reserved for brand and flag glyphs. The GitHub, Telegram, and LinkedIn links specifically use CoreUI brand classes (`cib-github`, `cib-telegram`, and `cib-linkedin`); their former PNG files are no longer used.

During frontend development, use:

```bash
npm run watch:css
```

## Project structure

```text
AxiomLite-Economy/
├── config/
│   ├── __init__.py
│   ├── app.py                 # Static application/window configuration
│   └── paths.py               # OS data paths and bundled resources
├── assets/
│   └── images/
│       └── icon.ico
├── src/
│   ├── backend/
│   │   └── api.py             # PyWebView JavaScript/Python bridge
│   ├── ui/
│   │   ├── templates/
│   │   │   └── index.html
│   │   └── static/
│   │       ├── scripts/economy/app.js
│   │       └── styles/
│   │           ├── custom.css
│   │           ├── tailwind.css
│   │           └── economy/input.css
│   ├── config.py              # Runtime paths and OS data directory
│   ├── core.py                # Transactions, users, and financial aggregates
│   ├── db.py                  # SQLite schema and migrations
│   ├── economy.py             # Economy facade
│   ├── exporters.py
│   ├── importers.py
│   ├── ledger.py
│   ├── price.py
│   ├── price_service.py
│   ├── settings.py
│   └── version.py
├── tests/
├── main.py
├── package.json
├── pyproject.toml
├── requirements.txt
└── requirements-dev.txt
```

## Backend/frontend boundary

The frontend only collects input and renders data. Python remains responsible for:

- validating amounts, dates, asset types, and quantities;
- all SQLite reads and writes;
- net-worth, cash-flow, monthly, and asset calculations;
- starting-balance settings;
- live/cached/fallback price handling;
- importing and exporting supported ledger formats.

`src/backend/api.py` is the only interface the browser layer should use for application operations. It returns JSON-safe dictionaries and serializes database access because PyWebView dispatches JavaScript API calls on worker threads.

## Local data and privacy

There is intentionally **no project `data/` directory** in this archive. Existing personal database or settings files were not included.

At runtime, mutable data is stored in the current user's application-data directory:

| Platform | Directory |
| --- | --- |
| Windows | `%APPDATA%/AxiomLite Economy/` |
| macOS | `~/Library/Application Support/AxiomLite Economy/` |
| Linux | `$XDG_DATA_HOME/AxiomLite Economy/` or `~/.local/share/AxiomLite Economy/` |

The directory contains:

- `database.sqlite3` — saved users and transactions;
- `settings.json` — starting balance and starting asset amounts;
- `price_cache.txt` and `price_cache_meta.json` — last known market-price values and metadata.

The database and settings are created on first launch. Nothing in the private runtime directory is bundled in the source archive.

## Existing functionality retained

- Income and expense transactions with date, person, and description.
- User/counterparty creation, renaming, and deletion.
- USDT and 18K gold purchase/sale tracking by quantity.
- Investment transfers excluded from regular cash-flow totals.
- Net-worth and monthly cash-flow calculations.
- Background USDT/gold price refresh with cached/fallback status.
- Import: TXT, CSV, JSON, TOML, YAML, SQL, SQLite.
- Export: TXT, CSV, JSON, TOML, YAML, SQL.

## Current rewrite scope

This pass focuses on replacing Tkinter, restructuring the UI/backend boundary, and redesigning the first-pass interface. Localization, a broader test redesign, settings UI, packaging polish, and later feature work are intentionally left for subsequent iterations.
