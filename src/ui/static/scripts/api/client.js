/* Desktop bridge transport. UI code should depend on this client, not PyWebView. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  const BRIDGE_NOT_READY = 'The application bridge is not ready. Restart the app and try again.';
  const contracts = namespace.apiContracts;

  if (!contracts || typeof contracts.validate !== 'function') {
    throw new Error('The frontend API contracts must load before the bridge client.');
  }

  function getBridge() {
    return window.pywebview?.api || null;
  }

  function isReady() {
    return Boolean(getBridge());
  }

  async function call(method, ...args) {
    if (typeof method !== 'string' || !method.trim()) {
      throw new TypeError('An API method name is required.');
    }

    contracts.validate(method, args);

    const api = getBridge();
    if (!api || typeof api[method] !== 'function') {
      throw new Error(BRIDGE_NOT_READY);
    }

    const response = await api[method](...args);
    if (!response || typeof response !== 'object' || Array.isArray(response)
      || typeof response.ok !== 'boolean') {
      throw new Error('The application returned an invalid response. Restart the app and try again.');
    }
    if (!response.ok) {
      const message = typeof response.error === 'string' && response.error.trim()
        ? response.error
        : 'The operation could not be completed.';
      throw new Error(message);
    }
    if (response.message != null && typeof response.message !== 'string') {
      throw new Error('The application returned an invalid response message.');
    }
    return response;
  }

  function whenReady(callback) {
    if (typeof callback !== 'function') {
      throw new TypeError('The ready callback must be a function.');
    }

    if (isReady()) {
      callback();
      return;
    }

    window.addEventListener('pywebviewready', callback, { once: true });
  }

  namespace.api = Object.freeze({ call, isReady, whenReady });
})();
