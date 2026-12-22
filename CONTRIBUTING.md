# Contributing to AxiomLite Economy

AxiomLite Economy is a **PyWebView desktop application**. Python owns application state, validation, database operations, calculations, price services, and import/export. The frontend is plain HTML, Tailwind CSS, daisyUI, and vanilla JavaScript.

## Development setup

```bash
python -m venv .venv
pip install -r requirements-dev.txt
python main.py
```

For frontend styles, wire the Tailwind CSS and daisyUI imports in `src/ui/static/styles/economy/input.css`, then run `npm run watch:css` in a separate terminal.

## Architecture rules

- Keep business logic in the Python domain layer (`core.py`, `economy.py`, and the import/export/price modules).
- Keep the PyWebView boundary in `src/backend/api.py`.
- Keep HTML in `src/ui/templates/` and browser code in `src/ui/static/scripts/`.
- Keep CSS sources in `src/ui/static/styles/`; generated CSS belongs in the same static directory.
- Frontend code must not calculate financial values or access SQLite directly. Request data and operations through `window.pywebview.api`.
- Exposed API methods must return JSON-safe values and user-presentable errors.
- Serialize operations that share the SQLite connection. PyWebView API calls run on worker threads.
- Do not add React or other frontend frameworks unless the architecture is deliberately revisited.
- Use Material Symbols Rounded for standard UI icons. Use CoreUI icons only for brand/flag glyphs, including the GitHub, Telegram, and LinkedIn links.
- Do not add personal data, database files, price caches, or `settings.json` to the repository.
- Do not recreate the removed project-local `data/` directory. Runtime data belongs in the OS application-data directory.

## Validation

Run the Python tests with:

```bash
pytest
```

The UI smoke test exercises the Python bridge without requiring a native window or display server. Test design and localization coverage will be expanded in a later pass.
