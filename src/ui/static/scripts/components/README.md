# UI Components

Small, dependency-light UI primitives shared by the desktop presentation layer.

## Current components

- `toast.js` — accessible transient notifications.
- `dialog.js` — safe open/close helpers for native HTML `<dialog>` elements.

Components attach to `window.FinanceApp.components` and should not call the
Python bridge directly. Keep application-specific workflows in page controllers
and pass content/data into components through explicit arguments.

## Loading order

`index.html` loads the API client and state store first, then reusable components,
and finally the page controller. Preserve this dependency order when adding a
new component.


## Form component

`form.js` provides presentation-only form helpers:

- `FinanceApp.components.form.setBusy(button, busy, label)` temporarily disables
  a button and restores its exact prior HTML and disabled state.
- `FinanceApp.components.form.validate(form, options)` uses native constraint
  validation, focuses the first invalid control when possible, and optionally
  asks the browser to report validation details.

It contains no finance rules, API calls, persistence, or product-specific text.

## API contracts

`api/contracts.js` must load before `api/client.js`. It defines the allow-listed
method names, argument counts, and basic transport-level argument types. It is
not a replacement for Python-side validation: domain rules remain authoritative
in the application layer. The client also checks the bridge response envelope
before returning a response to page controllers.

The supported load order in `index.html` is intentional: API contracts, API
client, state store, visual components, then page controllers.
