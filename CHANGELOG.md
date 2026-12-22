# Changelog

## [0.2.0] - 2026-12-23

### Fixed
- Corrected Tailwind content-scan paths so the HTML entry point and all nested JavaScript modules are scanned from the CSS source directory.
- Added a local Material Symbols stylesheet backed by the already-bundled WOFF2 font, and removed the missing IranSans font-face reference.
- Corrected Theme regression tests to normalize CSS whitespace before checking the staged theme configuration.
- Corrected the encrypted-backup dependency guidance to reference the actual runtime requirements file.

### Changed
- Aligned Python, npm, lockfile, README, and Changelog metadata at `0.2.0`; UI version labels continue to read the Python runtime version.
- Added the missing finance-core subpackages and UI runtime assets to the Python distribution configuration.
- Declared `cryptography` as a runtime dependency and added the `saldo` console-script alias while preserving the legacy entry point.
- Updated the project documentation and display labels to the Saldo brand while retaining the legacy application-data directory.

## [1.1.0] - 2026-11-05

### Added
- PyWebView desktop shell and a local HTML/JavaScript frontend.
- Thread-safe Python bridge for transactions, people, dashboard data, price refresh, and import/export dialogs.
- Responsive sidebar navigation, dashboard metrics, monthly activity chart, holdings, transaction ledger and editor, people management, financial overview, and import/export pages.
- OS-specific user-data directory configuration and separate application configuration under `config/`.

### Changed
- The project is now named **AxiomLite Economy**.
- Replaced the Tkinter UI modules with modular templates and static assets.
- SQLite is configured for PyWebView's worker-thread API calls; backend access is serialized by the API bridge.
- Runtime database, starting-balance settings, and price-cache files now live outside the source directory.
- Removed Matplotlib, Pillow, and the unused social PNGs. GitHub, Telegram, and LinkedIn use CoreUI brand icon classes.
- Framework/icon imports remain intentionally unconfigured for the project owner to add.

### Preserved
- Existing finance calculations, SQLite schema and migrations, investment transfer semantics, background price service, and ledger import/export formats.


All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project uses [Semantic Versioning](https://semver.org/):

- **PATCH** – backwards-compatible bug fixes
- **MINOR** – backwards-compatible features
- **MAJOR** – breaking changes

Releases are tagged `vMAJOR.MINOR.PATCH` (e.g. `v1.0.0`); the tag must match
`src/version.py`.

## [1.0.0] - 2026-10-10

Engineering/productionization work on top of 0.0.3. Existing behavior, UI and
SQLite databases remain compatible.

### Added
- `src/version.py` as the single source of truth for the version; the window
  title now shows it (`Personal Money Management App v0.0.3`).
- `pytest` test suite (`tests/`) covering the financial engine, database and
  migrations, ledger parser, every import/export format (with round trips),
  price providers/cache/fallback, the price service and settings.
- `pyproject.toml` (builds with `python -m build`); `requirements-dev.txt`.
- `src/price_service.py`: non-blocking price refresh in a single background
  worker; prices are labelled `fallback` / `cached` / `live`.
- Price cache metadata (`price`, `timestamp`, `provider`) in
  `data/price_cache_meta.json`; the last live gold price is reused at startup.
- `src/settings.py`: starting balances now live in `data/settings.json`
  instead of being hardcoded in `core.py` (defaults equal the old values).
- `.github/workflows/tests.yml` (CI) and `.github/workflows/release.yml`
  (tag/version check + GitHub Release).
- `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`.
- The `.txt` ledger accepts an optional 4th tag for assets, e.g.
  `[monthly buy] [USDT QTY 100.25]`.

### Changed
- Opening the app no longer blocks on HTTP requests (previously up to several
  seconds of frozen GUI when offline/slow).
- `PyYAML` is now declared as a dependency (YAML import/export needs it).
- `.gitignore` extended (runtime data, exports, IDE and build artifacts).

### Fixed
- TOML export crashed on any ordinary (non-asset) transaction because TOML has
  no `null`.
- TXT export rounded amounts to whole numbers and quantities to 6 decimals,
  and replaced a transaction's free-text reason with the asset shorthand.
  Round trips are now lossless.
- The import result's "skipped" count ignored lines/rows rejected by a loader.
- `src/__main__.py` documented a package name that no longer exists.

## [0.0.3] - 2026-09-29

### Added
- **Info** tab: net worth (Toman and USDT), cash flow, holdings, live prices
  and a net-worth breakdown, separated from the Dashboard chart.

### Changed
- Dashboard now contains only the chart, its title and the USDT/GOLD filters;
  the header shows a single net-worth line.

### Fixed
- `REPO_ROOT` in `src/config.py` pointed one directory too high after the
  package was flattened to `src/`, so `data/` could resolve outside the repo.

## [0.0.2] - 2026-09-25

### Added
- SQLite storage with users and transactions tables, schema migration, and
  foreign-key linked people.
- USDT and GOLD investment tracking (buy/sell as transfers excluded from
  spending) with live USDT/IRT and gold/IRT prices.
- Import (TXT, CSV, JSON, TOML, YAML, SQL, SQLite) and export (TXT, CSV, JSON,
  TOML, YAML, SQL).
- Tabs for Add Payment, Payments (sortable, editable), Users and
  Import/Export; dashboard chart with USDT/GOLD overlays.

### Changed
- Source reorganized from a single `src/AxiomEconomy` package into a modular
  `src/` layout (`core`, `db`, `ledger`, `importers`, `exporters`, `ui/`).

## [0.0.1] - 2026-09-16

### Added
- Initial release: economy analysis with USDT/IRT price fetching and a
  Tkinter interface (`src/AxiomEconomy`).
