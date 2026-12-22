# Contributing to Saldo

Saldo is a **PyWebView desktop application**. Python owns application state, validation, database operations, calculations, price services, and import/export. The frontend is plain HTML, Tailwind CSS, daisyUI, and vanilla JavaScript.

## Development setup

```bash
python -m venv .venv
python -m pip install -r requirements/dev.txt
python main.py
```

For frontend styles, install the locked npm dependencies with `npm ci`, edit `src/ui/static/styles/economy/input.css`, and run `npm run build` to regenerate the checked-in stylesheet.

## Architecture rules

- Keep domain and finance logic in `src/finance_core/`; keep application use cases in `src/finance_core/application/`.
- Keep the PyWebView boundary in `src/backend/api.py`.
- Keep the HTML entry point in `src/ui/index.html` and browser code in `src/ui/static/scripts/`.
- Keep CSS sources in `src/ui/static/styles/`; generated CSS belongs in the same static directory.
- Frontend code must not calculate financial values or access SQLite directly. Use the validated API client and its declared contracts.
- Exposed API methods must return JSON-safe values and user-presentable errors.
- Serialize operations that share the SQLite connection. PyWebView API calls run on worker threads.
- Do not add React or other frontend frameworks unless the architecture is deliberately revisited.
- Use Material Symbols Rounded for standard UI icons. Use CoreUI icons only for brand/flag glyphs.
- Do not add personal data, database files, price caches, or `settings.json` to the repository.
- Runtime data belongs in the OS application-data directory; do not recreate a project-local `data/` directory.
- Keep Python finance logic independent of PyWebView and browser APIs. Rust may be used for selected computational hot spots only after profiling demonstrates a measurable benefit.

## Versioning

The commit message format `Version X.Y.Z` is the canonical release-version convention. Keep `src/version.py`, `package.json`, the root version fields in `package-lock.json`, the README, and the top Changelog entry synchronized. `pyproject.toml` reads the Python version dynamically; do not duplicate a static version there. The current release line follows `0.x` versioning, so the next compatible feature release after `0.1.0` is `0.2.0`.

## Validation

Run the core checks from the repository root:

```bash
pytest -q
node --test tests/js/*.test.cjs
npm run build
python -m build
```

For packaging changes, inspect the wheel contents and test installation in a clean virtual environment before considering the distribution complete.
