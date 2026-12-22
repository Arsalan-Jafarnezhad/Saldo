# Saldo UI design tokens and themes

## Current support

- `tokens.css` defines the semantic design-token foundation.
- `custom.css` retains compatibility aliases (`--app-bg`, `--panel-bg`, etc.) so existing component styling remains visually stable.
- `accessibility.css` contains keyboard-focus, reduced-motion, forced-colors, and supporting-text contrast rules; it loads after the application styles.
- The complete, supported theme is `dark` only.
- `light-theme.css` contains a staged light palette, scoped to `data-theme="light"`; it is not exposed by the Theme Manager.
- The Theme Manager persists the current supported theme under `saldo-ui.theme.v1`.
- `light` is deliberately rejected by the manager until every legacy color in component CSS, embedded HTML styles, and DaisyUI styling has been migrated and contrast-audited.

## Rules for new styles

1. Prefer semantic variables such as `--saldo-surface-panel`, `--saldo-text-primary`, `--saldo-border-subtle`, and `--saldo-accent`.
2. Do not add a new hard-coded surface or text color if an existing semantic token fits.
3. Keep data-visualization colors semantically distinct from status colors.
4. Keep keyboard focus visible, respect reduced-motion preferences, and preserve native forced-colors behavior.
5. Do not make a theme selectable until all page states, dialogs, inputs, tables, empty states, charts, focus states, and print styles have been checked.
6. Keep persisted theme preference keys independent from the display brand and data-directory identifiers.

## JavaScript API

```javascript
window.FinanceApp.theme.init();
window.FinanceApp.theme.getTheme(); // "dark"
window.FinanceApp.theme.setTheme("dark");
window.FinanceApp.theme.subscribe((change) => { /* react to changes */ });
```

`setTheme("light")` currently throws `RangeError`; this is intentional and prevents a partial light theme from being exposed.


## Patch 13 — semantic color migration, phase 1

The app shell, navigation, top bar, dashboard metrics, and chart framing now use
role-oriented variables in `tokens.css`. Existing literal values were moved
without changing their color values, so the supported dark theme should retain
its current rendering. This is a token migration, not a visual redesign.

The remaining literals in `custom.css` are intentionally deferred to later
small migrations, mainly form controls, transaction tables, operation states,
export cards, dialog/toast details, and one-off asset/category accents. The
compiled `tailwind.css`, user-configurable contact-color defaults, and explicit
print-only black/white styles are not theme tokens and are not modified here.

Do not enable Light Theme from this patch. The remaining component colors still
need semantic mapping and contrast review before a second theme is safe.


## Patch 14 — form, table, operation, and dialog tokens

This patch migrates the form controls, transaction tables, empty states, overview
breakdown, import/export format cards, operation feedback, dialogs, toasts, and
loading spinner to semantic tokens. The existing dark-theme color values are
preserved; this is a token migration rather than a palette redesign.

The Patch 13 baseline contained 99 color literal occurrences in `custom.css`;
this patch reduces that count to 25 by migrating form controls, transaction
tables, operation feedback, export-format cards, dialogs, toasts, and the loading
spinner. Remaining literals are limited to secondary one-off accents and
responsive overlays/shadows scheduled for a separate review. User-configurable contact colors, generated Tailwind CSS, and
print-specific styles remain outside the theme token migration.

Do not enable Light Theme from this patch. Components still need a full visual
review and all embedded/third-party styles must be audited first.


## Patch 15 — remaining application and asset accents

Patch 15 completes the application-owned color-token migration in `custom.css`.
Secondary metric accents, USDT/gold identity colors, privacy notes, footer text,
icon buttons, responsive drawer overlays/shadows, and remaining shell details
now consume semantic tokens. The existing dark-theme values are preserved.

The payment-detail print palette is defined by print-scoped tokens in
`tokens.css` and consumed by the embedded print rules in `index.html`. The
contact-category color input defaults remain literal HTML/JavaScript values
on purpose: they are editable user preference defaults, not theme colors.
Generated `tailwind.css` and third-party vendor styles remain untouched.

After this patch, `custom.css` contains no raw color literals. This does not
mean every visual color in the full application is themeable: the contact
category defaults and generated/vendor CSS still require separate policy.
Light Theme remains disabled pending full visual and contrast verification.


## Patch 16 — compiled framework and component contrast audit

Patch 16 audits the generated Tailwind CSS / DaisyUI theme alongside the
application-owned styles. The checked build is Tailwind CSS v4.3.4 and exposes
DaisyUI component rules used by this UI, including buttons, inputs, selects,
tables, and modal surfaces. The active DaisyUI palette is dark-only; both the
HTML color-scheme metadata and the Theme Manager remain explicitly dark-only.
Do not enable `light` until a complete second palette is defined in both the
DaisyUI build source and runtime tokens, then visually verified across every
component and state.

The audit found two contrast issues and addresses them without changing the
application's layout or financial behavior:

- Form placeholder text previously used `#596b84` on `#0b1421` (approximately
  3.40:1). It now aliases `--saldo-text-placeholder` (`#91a0b6`), yielding
  approximately 6.96:1 on the input surface.
- The generated DaisyUI success foreground paired with its success fill was
  approximately 4.44:1. `--color-success-content` is now explicitly overridden
  to `oklch(35% .077 168.94)`, yielding approximately 4.79:1.

The new regression test parses the active CSS values and checks the relevant
contrast pairs, the dark-only configuration, stylesheet load order, and the
DaisyUI component selectors relied on by the UI. Ratios are calculated using
the WCAG sRGB relative-luminance formula after converting OKLCH values to sRGB.

Third-party CoreUI and icon styles are referenced from HTML but were not
included in the Patch 15 source snapshot used to build this patch. Their
contents are therefore not claimed as audited or modified here. The project
owner's full source tree should retain those vendor assets unchanged. Packaging
metadata was also outside the available Patch 15 snapshot; wheel / installer
resource inclusion remains a separate verification task.


## Patch 17 — staged Light Theme foundation

Patch 17 adds a complete application semantic palette in `light-theme.css` and
a matching DaisyUI Light theme definition to the Tailwind source file
`economy/input.css`. Dark remains the default and only selectable theme. The
HTML root keeps `data-theme="dark"`, and Theme Manager still rejects `light`.

The runtime light stylesheet is loaded after the framework, application tokens,
and component styles. Its selector is scoped to `:root[data-theme="light"]`,
so loading it has no effect on the existing dark appearance. It supplies both
Saldo semantic tokens and DaisyUI variables, allowing isolated preview/testing
without exposing a user-facing switch. The generated `tailwind.css` is not
rebuilt in this patch; the build source is prepared for the next controlled
asset-build step.

Before making Light selectable, visually inspect every page and interaction,
verify vendor styles and package asset inclusion, rebuild generated CSS using
the project's pinned toolchain, and test contrast for all states.


## Patch 18 — responsive shell and staged-theme preview QA

Patch 18 keeps the quick-add action compact at mobile widths while retaining
an explicit accessible name, and tightens the topbar spacing at viewports up to
360 CSS pixels. It does not expose Light Theme to users.

The staged Light palette was rendered in a Chromium preview with a mocked
PyWebView bridge and representative finance data. Dark and Light previews were
checked at desktop size; page navigation and the contact dialog were exercised.
Responsive shell widths were checked at 320, 360, 375, 390, 420, 720, 980, and
1280 CSS pixels. The 320-pixel topbar overflow found during this check is fixed
by the compact topbar rule.

The preview used only application-owned styles available in the source snapshot.
The referenced CoreUI and Material Symbols vendor styles/fonts were not present
in that snapshot, so icon glyph rendering and vendor-specific states were not
validated. The complete project should retain those vendor assets unchanged.
Native PyWebView packaging and a final release build remain required before
Light Theme can be enabled.
