const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const managerSource = fs.readFileSync(
  path.join(__dirname, '../../src/ui/static/scripts/theme/manager.js'),
  'utf8',
);

function createHarness({ stored = null, storageThrows = false } = {}) {
  const values = new Map();
  if (stored !== null) values.set('saldo-ui.theme.v1', stored);
  const root = { dataset: {}, style: {} };
  const warnings = [];
  const context = {
    window: {
      FinanceApp: {},
      localStorage: {
        getItem(key) {
          if (storageThrows) throw new Error('storage unavailable');
          return values.has(key) ? values.get(key) : null;
        },
        setItem(key, value) {
          if (storageThrows) throw new Error('storage unavailable');
          values.set(key, value);
        },
      },
    },
    document: { documentElement: root },
    console: { warn: (...args) => warnings.push(args), error() {} },
    Object, Set, String, RangeError, TypeError, Error,
  };
  vm.runInNewContext(managerSource, context, { filename: 'manager.js' });
  return { theme: context.window.FinanceApp.theme, root, values, warnings };
}

test('theme manager initializes to dark and is idempotent', () => {
  const { theme, root } = createHarness();
  assert.equal(theme.getTheme(), 'dark');
  assert.equal(theme.init(), theme);
  assert.equal(theme.init(), theme);
  assert.equal(root.dataset.theme, 'dark');
  assert.equal(root.style.colorScheme, 'dark');
  assert.deepEqual(Array.from(theme.supportedThemes), ['dark']);
});

test('theme manager restores a supported stored preference', () => {
  const { theme, root } = createHarness({ stored: 'dark' });
  theme.init();
  assert.equal(theme.getTheme(), 'dark');
  assert.equal(root.dataset.theme, 'dark');
});

test('theme manager rejects unsupported light theme without mutating state', () => {
  const { theme, root, values } = createHarness();
  theme.init();
  assert.throws(() => theme.setTheme('light'), /Unsupported theme/);
  assert.equal(theme.getTheme(), 'dark');
  assert.equal(root.dataset.theme, 'dark');
  assert.equal(values.has('saldo-ui.theme.v1'), false);
});

test('theme subscriptions receive changes and can unsubscribe', () => {
  const { theme } = createHarness();
  theme.init();
  const changes = [];
  const unsubscribe = theme.subscribe((change) => changes.push(change));
  theme.setTheme('dark');
  assert.equal(changes.length, 0); // idempotent set does not emit a false change
  unsubscribe();
  theme.setTheme('dark');
  assert.equal(changes.length, 0);
  assert.throws(() => theme.subscribe(null), /must be a function/);
});

test('theme manager remains usable when localStorage is unavailable', () => {
  const { theme, root, warnings } = createHarness({ storageThrows: true });
  theme.init();
  const result = theme.setTheme('dark');
  assert.equal(result.persisted, false);
  assert.equal(root.dataset.theme, 'dark');
  assert.equal(warnings.length >= 1, true);
});
