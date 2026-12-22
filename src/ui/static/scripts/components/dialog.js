/* Accessible helpers for native HTMLDialogElement instances. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});

  function resolveDialog(target) {
    if (typeof target === 'string') return document.querySelector(target);
    return target && typeof target === 'object' ? target : null;
  }

  function open(target, { focusSelector = null } = {}) {
    const dialog = resolveDialog(target);
    if (!dialog || typeof dialog.showModal !== 'function') {
      throw new TypeError('A valid HTML dialog element is required.');
    }
    if (!dialog.open) dialog.showModal();
    if (focusSelector) {
      const focusTarget = dialog.querySelector(focusSelector);
      if (focusTarget && typeof focusTarget.focus === 'function') focusTarget.focus();
    }
    return dialog;
  }

  function close(target, returnValue = '') {
    const dialog = resolveDialog(target);
    if (!dialog || typeof dialog.close !== 'function') {
      throw new TypeError('A valid HTML dialog element is required.');
    }
    if (dialog.open) dialog.close(String(returnValue));
    return dialog;
  }

  function isOpen(target) {
    const dialog = resolveDialog(target);
    return Boolean(dialog && dialog.open);
  }

  namespace.components = namespace.components || {};
  namespace.components.dialog = Object.freeze({ open, close, isOpen });
})();
