const test = require('node:test');
const assert = require('node:assert/strict');

const dialogsBySelector = new Map();
global.window = { FinanceApp: {} };
global.document = {
  querySelector(selector) {
    return dialogsBySelector.get(selector) || null;
  },
};

require('../../src/ui/static/scripts/state/store.js');
require('../../src/ui/static/scripts/components/dialog.js');

const { createStore } = window.FinanceApp.state;
const dialogComponent = window.FinanceApp.components.dialog;

test('store reads, writes and emits top-level change notifications', () => {
  const store = createStore({ page: 'dashboard', year: '2026' });
  const changes = [];
  const unsubscribe = store.subscribe((change) => changes.push(change));

  store.state.page = 'transactions';
  store.set('year', '2025');

  assert.equal(store.get('page'), 'transactions');
  assert.deepEqual(changes.map(({ key }) => key), ['page', 'year']);
  assert.equal(changes[0].previous, 'dashboard');
  assert.equal(changes[0].value, 'transactions');
  assert.equal(store.snapshot().year, '2025');
  assert.equal(Object.isFrozen(store.snapshot()), true);

  unsubscribe();
  store.set('year', '2024');
  assert.equal(changes.length, 2);
});

test('store validates inputs and isolates subscriber errors', () => {
  const store = createStore({ count: 0 });
  store.subscribe(() => { throw new Error('subscriber failure'); });
  const originalConsoleError = console.error;
  console.error = () => {};
  try {
    assert.doesNotThrow(() => store.set('count', 1));
  } finally {
    console.error = originalConsoleError;
  }
  assert.throws(() => store.update(null), /must be an object/);
  assert.throws(() => store.subscribe(null), /must be a function/);
  assert.equal(store.get('count'), 1);
  store.destroy();
});

test('dialog component opens, focuses and closes a native dialog', () => {
  const focusTarget = { focused: false, focus() { this.focused = true; } };
  const dialog = {
    open: false,
    returnValue: '',
    showModal() { this.open = true; },
    close(value) { this.open = false; this.returnValue = value; },
    querySelector(selector) { return selector === '#name' ? focusTarget : null; },
  };
  dialogsBySelector.set('#user-dialog', dialog);

  assert.equal(dialogComponent.isOpen('#user-dialog'), false);
  assert.equal(dialogComponent.open('#user-dialog', { focusSelector: '#name' }), dialog);
  assert.equal(dialogComponent.isOpen('#user-dialog'), true);
  assert.equal(focusTarget.focused, true);
  assert.equal(dialogComponent.close('#user-dialog', 'saved'), dialog);
  assert.equal(dialogComponent.isOpen(dialog), false);
  assert.equal(dialog.returnValue, 'saved');
});

test('dialog component rejects unknown or non-dialog targets', () => {
  assert.throws(() => dialogComponent.open('#missing'), /valid HTML dialog/);
  assert.throws(() => dialogComponent.close('#missing'), /valid HTML dialog/);
});
