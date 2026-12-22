/* Saldo theme manager. Dark is the only supported theme in this release. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  const STORAGE_KEY = 'saldo-ui.theme.v1';
  const SUPPORTED_THEMES = Object.freeze(['dark']);
  const listeners = new Set();
  let currentTheme = 'dark';
  let initialized = false;

  function normalizeTheme(value) {
    const theme = String(value || '').trim().toLowerCase();
    if (!SUPPORTED_THEMES.includes(theme)) {
      throw new RangeError(`Unsupported theme: ${theme || '(empty)'}. Supported themes: ${SUPPORTED_THEMES.join(', ')}.`);
    }
    return theme;
  }

  function notify(change) {
    for (const listener of [...listeners]) {
      try {
        listener(Object.freeze({ ...change }));
      } catch (error) {
        console.error('Saldo theme subscriber failed.', error);
      }
    }
  }

  function applyTheme(theme, { emit = true } = {}) {
    const root = document.documentElement;
    if (!root) throw new Error('Theme manager requires document.documentElement.');

    const previous = currentTheme;
    currentTheme = theme;
    root.dataset.theme = theme;
    if (root.style) root.style.colorScheme = theme;

    if (emit && previous !== theme) {
      notify({ theme, previousTheme: previous });
    }
    return theme;
  }

  function readStoredTheme() {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      return SUPPORTED_THEMES.includes(stored) ? stored : 'dark';
    } catch (error) {
      console.warn('Saldo theme preference could not be read; using the default theme.', error);
      return 'dark';
    }
  }

  function init() {
    if (initialized) return api;
    applyTheme(readStoredTheme(), { emit: false });
    initialized = true;
    return api;
  }

  function setTheme(value) {
    const theme = normalizeTheme(value);
    const previousTheme = currentTheme;
    applyTheme(theme);

    let persisted = true;
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch (error) {
      persisted = false;
      console.warn('Saldo theme changed for this session but could not be persisted.', error);
    }

    return Object.freeze({ theme, previousTheme, changed: previousTheme !== theme, persisted });
  }

  function subscribe(listener) {
    if (typeof listener !== 'function') {
      throw new TypeError('Theme subscriber must be a function.');
    }
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  function getTheme() {
    return currentTheme;
  }

  const api = Object.freeze({
    init,
    getTheme,
    setTheme,
    subscribe,
    get supportedThemes() { return SUPPORTED_THEMES; },
    get storageKey() { return STORAGE_KEY; },
  });

  namespace.theme = api;
})();
