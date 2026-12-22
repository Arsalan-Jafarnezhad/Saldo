/* Small observable state store for the vanilla-JavaScript desktop UI. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});

  function createStore(initialState = {}) {
    if (!initialState || typeof initialState !== 'object' || Array.isArray(initialState)) {
      throw new TypeError('Initial state must be a plain object.');
    }

    const listeners = new Set();
    let destroyed = false;
    const target = { ...initialState };

    function notify(key, value, previous) {
      const change = Object.freeze({
        key: String(key),
        value,
        previous,
        state: Object.freeze({ ...target }),
      });
      for (const listener of [...listeners]) {
        try {
          listener(change);
        } catch (error) {
          console.error('FinanceApp state subscriber failed.', error);
        }
      }
    }

    const state = new Proxy(target, {
      set(object, property, value) {
        const previous = object[property];
        if (Object.is(previous, value)) return true;
        object[property] = value;
        if (!destroyed) notify(property, value, previous);
        return true;
      },
      deleteProperty(object, property) {
        if (!Object.prototype.hasOwnProperty.call(object, property)) return true;
        const previous = object[property];
        delete object[property];
        if (!destroyed) notify(property, undefined, previous);
        return true;
      },
    });

    return Object.freeze({
      state,
      get(key) {
        return state[key];
      },
      set(key, value) {
        state[key] = value;
        return value;
      },
      update(patch) {
        if (!patch || typeof patch !== 'object' || Array.isArray(patch)) {
          throw new TypeError('State update must be an object.');
        }
        Object.entries(patch).forEach(([key, value]) => { state[key] = value; });
        return Object.freeze({ ...target });
      },
      snapshot() {
        return Object.freeze({ ...target });
      },
      subscribe(listener) {
        if (typeof listener !== 'function') {
          throw new TypeError('State subscriber must be a function.');
        }
        if (destroyed) return () => {};
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
      destroy() {
        destroyed = true;
        listeners.clear();
      },
    });
  }

  namespace.state = Object.freeze({ createStore });
})();
