# Page Controllers

Page controllers own page-specific presentation behavior and read-only UI filtering.
They do not call the Python bridge directly and must not contain persistence or
financial business rules.

## Current controllers

- `transactions.js`: transaction filtering and transaction-table rendering.
- `contacts.js`: contact filtering, grouped contact rendering, and the transaction
  counterparty select options.

## Contract

Each controller is registered under `window.FinanceApp.pages` and exposes a
`createController(dependencies)` factory. Dependencies are injected by the
application orchestrator (`economy/app.js`) so the modules can be tested without
PyWebView or a browser runtime.

Keep dependencies narrow. A page module should receive only the DOM access,
formatting, escaping, and state access functions it needs. It must not import or
reference `window.pywebview`, SQLite, or domain classes.

Load page scripts after shared API/components and before `economy/app.js` in the
HTML shell. Add Node tests for filtering and rendered output whenever behavior is
changed.

## Dashboard and overview controllers

- `dashboard.js` owns dashboard metric presentation, price status, monthly chart rendering, and recent-transaction table placement.
- `overview.js` owns the financial overview breakdown and monthly summary table.

Both controllers receive formatting and DOM helpers through explicit dependencies. They do not call the Python bridge or own persisted state. Load them before `economy/app.js`.
