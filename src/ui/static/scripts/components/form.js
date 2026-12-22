/* Small form primitives shared by the desktop UI; no business rules live here. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  const busySnapshots = new WeakMap();

  function setBusy(button, busy, busyText = 'Working...') {
    if (!button || typeof button !== 'object') return false;

    if (busy) {
      if (busySnapshots.has(button)) return true;
      busySnapshots.set(button, {
        disabled: Boolean(button.disabled),
        html: String(button.innerHTML ?? ''),
      });
      button.disabled = true;

      const spinner = document.createElement('span');
      spinner.className = 'loading loading-spinner loading-xs';
      spinner.setAttribute('aria-hidden', 'true');
      button.replaceChildren(spinner, document.createTextNode(` ${String(busyText)}`));
      return true;
    }

    const snapshot = busySnapshots.get(button);
    if (!snapshot) return false;
    button.innerHTML = snapshot.html;
    button.disabled = snapshot.disabled;
    busySnapshots.delete(button);
    return true;
  }

  function validate(form, { report = true } = {}) {
    if (!form || typeof form.checkValidity !== 'function') {
      throw new TypeError('A valid HTML form element is required.');
    }

    const valid = form.checkValidity();
    if (!valid) {
      const invalid = form.querySelector?.(':invalid:not(:disabled)');
      if (invalid && typeof invalid.focus === 'function') invalid.focus();
      if (report && typeof form.reportValidity === 'function') form.reportValidity();
    }
    return valid;
  }

  namespace.components = namespace.components || {};
  namespace.components.form = Object.freeze({ setBusy, validate });
})();
