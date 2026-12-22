/* Reusable, dependency-light toast component for the desktop UI. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  const ICONS = Object.freeze({
    success: 'check_circle',
    error: 'error',
    warning: 'warning',
  });
  const VALID_TYPES = new Set(Object.keys(ICONS));
  const DEFAULT_DURATION_MS = 3600;

  function show(message, type = 'success', durationMs = DEFAULT_DURATION_MS) {
    const region = document.querySelector('#toast-region');
    if (!region) {
      console.warn('Toast region is missing; notification was not displayed.');
      return null;
    }

    const normalizedType = VALID_TYPES.has(type) ? type : 'success';
    const duration = Number.isFinite(Number(durationMs))
      ? Math.max(0, Number(durationMs))
      : DEFAULT_DURATION_MS;

    const node = document.createElement('div');
    node.className = `toast-message toast-${normalizedType}`;
    node.setAttribute('role', normalizedType === 'error' ? 'alert' : 'status');

    const icon = document.createElement('span');
    icon.className = 'material-symbols-rounded';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = ICONS[normalizedType];

    const text = document.createElement('span');
    text.textContent = String(message ?? '');

    node.append(icon, text);
    region.append(node);

    if (duration > 0) {
      window.setTimeout(() => node.remove(), duration);
    }
    return node;
  }

  namespace.components = namespace.components || {};
  namespace.components.toast = Object.freeze({ show });
})();
